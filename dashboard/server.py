#!/usr/bin/env python3
"""
Home hub dashboard - backend (Galaxy Tab S5e wall panel).

Serves index.html and one JSON endpoint (/api/data) with:
  * weather   - Open-Meteo (free, no API key)
  * rates     - official National Bank of Ukraine (NBU) exchange rates
  * calendar  - your Google / Outlook / any iCal (.ics) calendars
  * station   - the BLUETTI via the PPSMonitor app (ESP32-format /status), with a 24-hour history
  * schedule  - Prykarpattiaoblenergo outage queue; air-raid alerts with a 24-hour log

Standard library only (plus the optional `tzdata` pip package on Android/Termux).
Run:  python server.py                      (uses config.json next to this file)
      python server.py --config other.json --port 8090
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    sys.exit("Python 3.9+ is required (zoneinfo).")

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "index.html")
USER_AGENT = "home-hub-dashboard/1.0"
STATE_FILE = os.environ.get("HUB_DASHBOARD_STATE") or os.path.expanduser("~/.local/state/home-hub-dashboard.json")

DEFAULT_CONFIG = {
    "bind": "127.0.0.1",
    "port": 8080,
    "timezone": "Europe/Kyiv",
    "lang": "en",
    "location": {"name": "Kyiv", "lat": 50.45, "lon": 30.52},
    "currencies": ["USD", "EUR"],
    "rate_history_days": 30,
    "calendars": [],
    "days_ahead": 7,
    "max_events": 20,
    "weather": {"hourly_hours": 24, "hourly_step": 2, "days": 7},
    "night": {"start": "23:00", "end": "07:00", "brightness": 0.25},
    "power": {"status_url": "", "queue": "", "schedule_url": ""},
    "air_raid": {"enabled": True, "provider": "ubilling", "region": "", "label": ""},
    "notifications": {"enabled": True, "max": 6, "ignore": []},
    "apps": {"clock": "com.sec.android.app.clockpackage", "calendar": "com.samsung.android.calendar",
             "weather": "com.sec.android.daemonapp"},
    "refresh_minutes": {"weather": 15, "rates": 30, "calendar": 10,
                        "station": 0.5, "schedule": 15, "air_raid": 0.5, "notifications": 0.08},
}


# --------------------------------------------------------------------------- config

class Config:
    """Loads config.json and reloads it automatically when the file changes."""

    def __init__(self, path):
        self.path = path
        self.mtime = None
        self.data = None
        self.lock = threading.Lock()
        self.reload_if_changed()

    def reload_if_changed(self):
        with self.lock:
            try:
                m = os.path.getmtime(self.path)
            except OSError:
                m = None
            if self.data is not None and m == self.mtime:
                return False
            cfg = json.loads(json.dumps(DEFAULT_CONFIG))
            if m is not None:
                with open(self.path, encoding="utf-8") as f:
                    user = json.load(f)
                for k, v in user.items():
                    if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                        cfg[k].update(v)
                    else:
                        cfg[k] = v
            else:
                log(f"config file {self.path} not found - using defaults")
            self.data, self.mtime = cfg, m
            return True


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, file=sys.stderr, flush=True)


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class Cached:
    """Caches a slow function; on failure keeps serving the last good value."""

    def __init__(self, fn):
        self.fn = fn
        self.lock = threading.Lock()
        self.value = None
        self.updated = 0.0
        self.error = None

    def reset(self):
        with self.lock:
            self.updated = 0.0

    def get(self, cfg, ttl_minutes):
        with self.lock:
            if self.value is not None and time.time() - self.updated < ttl_minutes * 60:
                return self._out()
            try:
                self.value = self.fn(cfg)
                self.error = None
            except Exception as e:  # network down, API change, bad config...
                self.error = f"{type(e).__name__}: {e}"
                log(f"{self.fn.__name__} failed: {self.error}")
                if self.value is None:
                    self.updated = time.time() - ttl_minutes * 60 + 60  # retry in 1 min
                    return self._out()
            self.updated = time.time()
            return self._out()

    def _out(self):
        return {
            "data": self.value,
            "updated": datetime.fromtimestamp(self.updated, timezone.utc).isoformat() if self.updated else None,
            "error": self.error,
        }


# --------------------------------------------------------------------------- weather

def get_weather(cfg):
    loc = cfg["location"]
    w = {**DEFAULT_CONFIG["weather"], **(cfg.get("weather") or {})}
    params = {
        "latitude": loc["lat"],
        "longitude": loc["lon"],
        "timezone": cfg["timezone"],
        "current": ("temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,"
                    "wind_gusts_10m,pressure_msl,precipitation,is_day"),
        "hourly": "temperature_2m,weather_code,precipitation_probability,is_day",
        "daily": ("weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                  "precipitation_sum,wind_speed_10m_max,sunrise,sunset"),
        "forecast_days": int(w["days"]) + 1,
        "wind_speed_unit": "ms",
    }
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
    d = json.loads(fetch(url))
    cur = d["current"]
    now_hour = cur["time"][:13]  # "2026-12-19T22"
    h = d["hourly"]
    start = next((i for i, t in enumerate(h["time"]) if t[:13] >= now_hour), 0)
    hourly = []
    step = max(1, int(w["hourly_step"]))
    for i in range(start + step, min(start + 1 + int(w["hourly_hours"]), len(h["time"])), step):
        hourly.append({
            "time": h["time"][i],
            "temp": h["temperature_2m"][i],
            "code": h["weather_code"][i],
            "pop": h["precipitation_probability"][i],
            "is_day": h["is_day"][i],
        })
    dd = d["daily"]
    daily = [{
        "date": dd["time"][i],
        "code": dd["weather_code"][i],
        "max": dd["temperature_2m_max"][i],
        "min": dd["temperature_2m_min"][i],
        "pop": dd["precipitation_probability_max"][i],
        "rain_mm": dd["precipitation_sum"][i],
        "wind_max": dd["wind_speed_10m_max"][i],
        "sunrise": dd["sunrise"][i],
        "sunset": dd["sunset"][i],
    } for i in range(len(dd["time"]))]
    return {
        "current": {
            "temp": cur["temperature_2m"],
            "feels": cur["apparent_temperature"],
            "humidity": cur["relative_humidity_2m"],
            "wind": cur["wind_speed_10m"],
            "gusts": cur.get("wind_gusts_10m"),
            "pressure": cur.get("pressure_msl"),
            "precip": cur.get("precipitation"),
            "code": cur["weather_code"],
            "is_day": cur["is_day"],
        },
        "hourly": hourly,
        "daily": daily,
    }


# --------------------------------------------------------------------------- NBU rates

def _nbu_date(s):
    d, m, y = s.split(".")
    return date(int(y), int(m), int(d))


def get_rates(cfg):
    tz = ZoneInfo(cfg["timezone"])
    today = datetime.now(tz).date()
    start = today - timedelta(days=int(cfg["rate_history_days"]))
    end = today + timedelta(days=7)  # NBU publishes the next business day's rate in advance
    out = []
    for cc in cfg["currencies"]:
        url = ("https://bank.gov.ua/NBU_Exchange/exchange_site?"
               f"start={start:%Y%m%d}&end={end:%Y%m%d}&valcode={cc.lower()}"
               "&sort=exchangedate&order=asc&json")
        rows = json.loads(fetch(url))
        if not rows:
            raise ValueError(f"NBU returned no data for {cc}")
        series = sorted(
            ({"date": _nbu_date(r["exchangedate"]), "rate": float(r["rate_per_unit"]),
              "calc": r.get("calcdate"), "name": r.get("txt"), "en": r.get("enname")} for r in rows),
            key=lambda x: x["date"])
        past = [x for x in series if x["date"] <= today]
        future = [x for x in series if x["date"] > today]
        cur = past[-1] if past else series[0]
        # previous official fixing = last entry calculated on a different day
        prev = next((x for x in reversed(past) if x["calc"] != cur["calc"]), None)
        nxt = future[-1] if future and future[-1]["calc"] != cur["calc"] else None
        out.append({
            "cc": cc.upper(),
            "name": cur["name"],
            "enname": cur["en"],
            "today": {"date": cur["date"].isoformat(), "rate": cur["rate"]},
            "delta": round(cur["rate"] - prev["rate"], 4) if prev else None,
            "next": ({"date": nxt["date"].isoformat(), "rate": nxt["rate"],
                      "delta": round(nxt["rate"] - cur["rate"], 4)} if nxt else None),
            "history": [{"date": x["date"].isoformat(), "rate": x["rate"]} for x in series],
        })
    return out


# --------------------------------------------------------------------------- calendar (iCal)

# Outlook / Exchange publish Windows time-zone names; map the common ones.
WINDOWS_TZ = {
    "FLE Standard Time": "Europe/Kyiv",
    "E. Europe Standard Time": "Europe/Chisinau",
    "GTB Standard Time": "Europe/Bucharest",
    "Central European Standard Time": "Europe/Warsaw",
    "Central Europe Standard Time": "Europe/Budapest",
    "W. Europe Standard Time": "Europe/Berlin",
    "Romance Standard Time": "Europe/Paris",
    "GMT Standard Time": "Europe/London",
    "Turkey Standard Time": "Europe/Istanbul",
    "Israel Standard Time": "Asia/Jerusalem",
    "UTC": "UTC",
    "Coordinated Universal Time": "UTC",
    "Eastern Standard Time": "America/New_York",
    "Central Standard Time": "America/Chicago",
    "Mountain Standard Time": "America/Denver",
    "Pacific Standard Time": "America/Los_Angeles",
}
WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _tz(name, default):
    if not name:
        return default
    name = name.strip().strip('"')
    name = WINDOWS_TZ.get(name, name)
    if name.startswith("/"):  # some exporters prefix "/mozilla.org/..."
        name = "/".join(name.split("/")[-2:])
    try:
        return ZoneInfo(name)
    except Exception:
        return default


def _unfold(text):
    lines = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        elif raw:
            lines.append(raw)
    return lines


def _parse_line(line):
    inq = False
    for i, ch in enumerate(line):
        if ch == '"':
            inq = not inq
        elif ch == ":" and not inq:
            break
    else:
        return None
    head, value = line[:i], line[i + 1:]
    parts = head.split(";")
    params = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.upper()] = v.strip('"')
    return parts[0].upper(), params, value


def _unescape(s):
    return (s.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",")
             .replace("\\;", ";").replace("\\\\", "\\"))


def _parse_dt(value, params, default_tz):
    """Returns (date, None) for all-day values or (naive datetime, tzinfo)."""
    value = value.strip()
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", value):
        return date(int(value[:4]), int(value[4:6]), int(value[6:8])), None
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})?(Z?)", value)
    if not m:
        raise ValueError(f"bad date-time {value!r}")
    naive = datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]), int(m[6] or 0))
    tz = timezone.utc if m[7] == "Z" else _tz(params.get("TZID"), default_tz)
    return naive, tz


def _parse_duration(s):
    m = re.fullmatch(r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", s.strip())
    if not m:
        return None
    td = timedelta(weeks=int(m[2] or 0), days=int(m[3] or 0), hours=int(m[4] or 0),
                   minutes=int(m[5] or 0), seconds=int(m[6] or 0))
    return -td if m[1] == "-" else td


def _to_event_tz(value, vtz, etz):
    """Express a parsed value in the event's own time zone (naive) so it can be compared."""
    if isinstance(value, datetime) and vtz is not None and etz is not None and vtz != etz:
        return value.replace(tzinfo=vtz).astimezone(etz).replace(tzinfo=None)
    return value


def parse_ics(text, default_tz):
    events, cur, skip = [], None, 0
    for line in _unfold(text):
        up = line.upper()
        if up == "BEGIN:VEVENT":
            cur = {"exdates": set(), "rrule": None, "summary": "", "location": "",
                   "status": "", "uid": None, "recurrence_id": None, "_end": None, "_dur": None}
            continue
        if cur is None:
            continue
        if up.startswith("BEGIN:"):  # VALARM etc.
            skip += 1
            continue
        if up.startswith("END:") and skip:
            skip -= 1
            continue
        if skip:
            continue
        if up == "END:VEVENT":
            if "start" in cur:
                events.append(cur)
            cur = None
            continue
        parsed = _parse_line(line)
        if not parsed:
            continue
        name, params, value = parsed
        try:
            if name == "DTSTART":
                cur["start"], cur["tz"] = _parse_dt(value, params, default_tz)
            elif name == "DTEND":
                cur["_end"] = _parse_dt(value, params, default_tz)
            elif name == "DURATION":
                cur["_dur"] = _parse_duration(value)
            elif name == "SUMMARY":
                cur["summary"] = _unescape(value)
            elif name == "LOCATION":
                cur["location"] = _unescape(value)
            elif name == "STATUS":
                cur["status"] = value.strip().upper()
            elif name == "UID":
                cur["uid"] = value.strip()
            elif name == "RRULE":
                cur["rrule"] = {k.upper(): v for k, v in
                                (p.split("=", 1) for p in value.split(";") if "=" in p)}
            elif name == "EXDATE":
                for v in value.split(","):
                    cur["exdates"].add(_parse_dt(v, params, default_tz))
            elif name == "RECURRENCE-ID":
                cur["recurrence_id"] = _parse_dt(value, params, default_tz)
        except (ValueError, KeyError):
            continue

    # normalise: duration, exdates and recurrence ids expressed in the event's zone
    for ev in events:
        start, etz = ev["start"], ev.get("tz")
        all_day = not isinstance(start, datetime)
        if ev["_end"] is not None:
            end_v, end_tz = ev["_end"]
            end_v = _to_event_tz(end_v, end_tz, etz)
            if all_day and isinstance(end_v, datetime):
                end_v = end_v.date()
            ev["duration"] = end_v - start if type(end_v) is type(start) else timedelta(0)
        elif ev["_dur"] is not None:
            ev["duration"] = ev["_dur"]
        else:
            ev["duration"] = timedelta(days=1) if all_day else timedelta(0)
        if all_day and ev["duration"] < timedelta(days=1):
            ev["duration"] = timedelta(days=1)
        ev["exdates"] = {_to_event_tz(v, vtz, etz) for v, vtz in ev["exdates"]}
        if ev["recurrence_id"] is not None:
            v, vtz = ev["recurrence_id"]
            ev["recurrence_id"] = _to_event_tz(v, vtz, etz)
    return events


def _byday(rr):
    out = []
    for tok in rr.get("BYDAY", "").split(","):
        m = re.fullmatch(r"([+-]?\d+)?(MO|TU|WE|TH|FR|SA|SU)", tok.strip().upper())
        if m:
            out.append((int(m[1]) if m[1] else None, WEEKDAYS[m[2]]))
    return out


def _nth_weekday(y, m, n, wd):
    ndays = monthrange(y, m)[1]
    if n > 0:
        day = 1 + (wd - date(y, m, 1).weekday()) % 7 + (n - 1) * 7
    else:
        day = ndays - (date(y, m, ndays).weekday() - wd) % 7 + (n + 1) * 7
    return day if 1 <= day <= ndays else None


def _month_days(y, m, rr, start_day, byday):
    ndays = monthrange(y, m)[1]
    days = set()
    if "BYMONTHDAY" in rr:
        for t in rr["BYMONTHDAY"].split(","):
            n = int(t)
            d = n if n > 0 else ndays + n + 1
            if 1 <= d <= ndays:
                days.add(d)
    if byday:
        bd = set()
        for n, wd in byday:
            if n is None:
                bd.update(d for d in range(1, ndays + 1) if date(y, m, d).weekday() == wd)
            else:
                d = _nth_weekday(y, m, n, wd)
                if d:
                    bd.add(d)
        days = (days & bd) if "BYMONTHDAY" in rr else bd
    if "BYMONTHDAY" not in rr and not byday and start_day <= ndays:
        days.add(start_day)
    ds = sorted(days)
    if "BYSETPOS" in rr and ds:
        sel = set()
        for t in rr["BYSETPOS"].split(","):
            n = int(t)
            i = n - 1 if n > 0 else len(ds) + n
            if 0 <= i < len(ds):
                sel.add(ds[i])
        ds = sorted(sel)
    return ds


def _candidates(start, rr, horizon):
    """Occurrence starts in ascending order, beginning with DTSTART, up to `horizon` (a date)."""
    freq = rr.get("FREQ", "").upper()
    interval = max(1, int(rr.get("INTERVAL", "1") or 1))
    is_dt = isinstance(start, datetime)
    d0 = start.date() if is_dt else start
    tm = start.time() if is_dt else None

    def mk(d):
        return datetime.combine(d, tm) if is_dt else d

    byday = _byday(rr)
    wdset = {w for _, w in byday}
    bymonth = [int(x) for x in rr["BYMONTH"].split(",")] if "BYMONTH" in rr else None
    yield start
    if freq == "DAILY":
        d = d0
        while d <= horizon:
            d += timedelta(days=interval)
            if (wdset and d.weekday() not in wdset) or (bymonth and d.month not in bymonth):
                continue
            yield mk(d)
    elif freq == "WEEKLY":
        wds = sorted(wdset) or [d0.weekday()]
        week = d0 - timedelta(days=d0.weekday())
        while week <= horizon:
            for wd in wds:
                d = week + timedelta(days=wd)
                if d > d0:
                    yield mk(d)
            week += timedelta(weeks=interval)
    elif freq == "MONTHLY":
        y, m = d0.year, d0.month
        while date(y, m, 1) <= horizon:
            if not bymonth or m in bymonth:
                for day in _month_days(y, m, rr, d0.day, byday):
                    d = date(y, m, day)
                    if d > d0:
                        yield mk(d)
            m += interval
            y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    elif freq == "YEARLY":
        y = d0.year
        while date(y, 1, 1) <= horizon:
            for mo in (bymonth or [d0.month]):
                if byday or "BYMONTHDAY" in rr:
                    days = _month_days(y, mo, rr, d0.day, byday)
                else:
                    days = [d0.day] if d0.day <= monthrange(y, mo)[1] else []
                for day in days:
                    d = date(y, mo, day)
                    if d > d0:
                        yield mk(d)
            y += interval


def expand_event(ev, win_start, win_end, local_tz, skip=frozenset()):
    """Occurrences of `ev` overlapping [win_start, win_end) (aware datetimes)."""
    start, etz = ev["start"], ev.get("tz") or local_tz
    all_day = not isinstance(start, datetime)
    dur = ev["duration"]

    def overlaps(s):
        if all_day:
            return s + dur > win_start.date() and s < win_end.date()
        s_a = s.replace(tzinfo=etz)
        return (s + dur).replace(tzinfo=etz) > win_start and s_a < win_end

    rr = ev["rrule"]
    if not rr:
        return [start] if overlaps(start) else []
    count = int(rr["COUNT"]) if "COUNT" in rr else None
    until = None
    if "UNTIL" in rr:
        u, utz = _parse_dt(rr["UNTIL"], {}, etz)
        if all_day:
            until = u.date() if isinstance(u, datetime) else u
        elif isinstance(u, datetime):
            until = _to_event_tz(u, utz, etz)
        else:
            until = datetime.combine(u, datetime.max.time())
    horizon = win_end.date() + timedelta(days=1)
    out = []
    for n, s in enumerate(_candidates(start, rr, horizon), 1):
        if (count is not None and n > count) or (until is not None and s > until):
            break
        if (s.date() if isinstance(s, datetime) else s) > horizon or n > 50000:
            break
        if s in ev["exdates"] or s in skip:
            continue
        if overlaps(s):
            out.append(s)
    return out


def get_calendar(cfg):
    local_tz = ZoneInfo(cfg["timezone"])
    now = datetime.now(local_tz)
    win_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    win_end = win_start + timedelta(days=int(cfg["days_ahead"]))
    items, errors = [], []
    for cal in cfg["calendars"]:
        name = cal.get("name", "Calendar")
        try:
            if cal.get("file"):
                path = cal["file"] if os.path.isabs(cal["file"]) else os.path.join(HERE, cal["file"])
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = f.read()
            else:
                url = re.sub(r"^webcals?://", "https://", cal["url"].strip())
                text = fetch(url, timeout=30).decode("utf-8", errors="replace")
            events = parse_ics(text, local_tz)
            overrides = {}
            for ev in events:
                if ev["recurrence_id"] is not None:
                    overrides.setdefault(ev["uid"], set()).add(ev["recurrence_id"])
            for ev in events:
                if ev["status"] == "CANCELLED":
                    continue
                skip = overrides.get(ev["uid"], frozenset()) if ev["recurrence_id"] is None else frozenset()
                for s in expand_event(ev, win_start, win_end, local_tz, skip):
                    etz = ev.get("tz") or local_tz
                    if isinstance(s, datetime):
                        sa = s.replace(tzinfo=etz).astimezone(local_tz)
                        ea = (s + ev["duration"]).replace(tzinfo=etz).astimezone(local_tz)
                        if ea <= now and ev["duration"] > timedelta(0):
                            continue  # already finished today
                        if ev["duration"] == timedelta(0) and sa < now:
                            continue
                        items.append({"title": ev["summary"], "location": ev["location"],
                                      "allDay": False, "start": sa.isoformat(), "end": ea.isoformat(),
                                      "calendar": name, "color": cal.get("color", "#4f9cf9"),
                                      "_key": sa})
                    else:
                        items.append({"title": ev["summary"], "location": ev["location"],
                                      "allDay": True, "start": s.isoformat(),
                                      "end": (s + ev["duration"]).isoformat(),
                                      "calendar": name, "color": cal.get("color", "#4f9cf9"),
                                      "_key": datetime.combine(max(s, win_start.date()),
                                                               datetime.min.time(), local_tz)
                                              - timedelta(seconds=1)})
        except Exception as e:
            errors.append(f"{name}: {type(e).__name__}: {e}")
            log(f"calendar {name} failed: {e}")
    items.sort(key=lambda x: (x["_key"], x["title"]))
    for x in items:
        del x["_key"]
    if errors and not items and cfg["calendars"] and len(errors) == len(cfg["calendars"]):
        raise RuntimeError("; ".join(errors))
    return {"events": items[: int(cfg["max_events"])], "errors": errors}


# --------------------------------------------------------------------------- power station (PPS Monitor)

STATION_FIELDS = ("connected", "stale", "battery", "grid_present", "remaining_minutes",
                  "time_to_full_minutes", "input_watts", "output_watts", "charging",
                  "ac_input_volts", "model", "station_name", "last_update_seconds", "capacity_wh")


class StationHistory:
    """The last 24 hours of station readings in 5-minute slots, kept across restarts in STATE_FILE.
    Each slot: [slot start (epoch s), battery %, grid (1/0/None), peak output W, peak input W]."""
    SLOT = 300
    SLOTS = 24 * 12

    def __init__(self):
        self.lock = threading.Lock()
        self.slots = {}

    def load(self, saved):
        with self.lock:
            for row in saved or []:
                if isinstance(row, list) and len(row) == 5:
                    self.slots[int(row[0])] = row
            self._trim(time.time())

    def _trim(self, now):
        oldest = now - self.SLOTS * self.SLOT
        for k in [k for k in self.slots if k < oldest]:
            del self.slots[k]

    def record(self, d, now=None):
        if d.get("stale") or d.get("battery") is None:
            return
        now = now or time.time()
        k = int(now // self.SLOT * self.SLOT)
        g = d.get("grid_present")
        out, inp = d.get("output_watts"), d.get("input_watts")
        with self.lock:
            row = self.slots.get(k)
            if row is None:
                row = self.slots[k] = [k, None, None, None, None]
            row[1] = round(float(d["battery"]), 1)
            if g is not None:
                row[2] = 0 if (row[2] == 0 or not g) else 1     # any outage in the slot counts
            if out is not None:
                row[3] = max(row[3] or 0, round(out))
            if inp is not None:
                row[4] = max(row[4] or 0, round(inp))
            self._trim(now)

    def rows(self):
        with self.lock:
            return [self.slots[k] for k in sorted(self.slots)]


HISTORY = StationHistory()


def get_station(cfg):
    """Live readings in the ESP32 /status format: the PPSMonitor app on this tablet
    (`http://127.0.0.1:8765/status`) or a PPS Monitor ESP32."""
    url = (cfg.get("power") or {}).get("status_url")
    if not url:
        return None
    d = json.loads(fetch(url, timeout=8))
    out = {k: d.get(k) for k in STATION_FIELDS}
    HISTORY.record(out)
    return out


DEFAULT_SCHEDULE_URL = "https://be-svitlo.oe.if.ua/schedule-by-queue?queue={queue}"


def _hm_minutes(s):
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(s).strip())
    if not m or int(m[2]) >= 60:
        return None
    v = int(m[1]) * 60 + int(m[2])
    return v if v <= 1440 else None


def parse_schedule(data, queue):
    """Prykarpattiaoblenergo JSON -> {"YYYY-MM-DD": [[from_min, to_min], ...]} (merged, end exclusive).
    Mirrors OutageSchedule.parse() in PPSMonitor: an empty list is a day without outages."""
    if isinstance(data, dict):
        data = data.get("schedule") or []
    days, updated = {}, ""
    for d in data if isinstance(data, list) else []:
        m = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})", str(d.get("eventDate", "")))
        lst = (d.get("queues") or {}).get(queue)
        if not m or lst is None:
            continue
        raw, ok = [], True
        for iv in lst:
            a, b = _hm_minutes(iv.get("from")), _hm_minutes(iv.get("to"))
            if a is None or b is None or a >= 1440:
                ok = False
                break
            raw.append([a, 1440 if b <= a else b])   # "00:00" or past midnight = until end of day
        if not ok:
            continue
        merged = []
        for a, b in sorted(raw):
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        days[f"{m[3]}-{m[2]}-{m[1]}"] = merged
        upd = re.findall(r"\d{2}:\d{2}", str(d.get("scheduleApprovedSince", "")))
        if upd:
            updated = str(d.get("scheduleApprovedSince"))
    return {"days": days, "approved": updated}


def get_schedule(cfg):
    p = cfg.get("power") or {}
    queue = str(p.get("queue") or "").strip()
    if not queue:
        return None
    url = (p.get("schedule_url") or DEFAULT_SCHEDULE_URL).replace("{queue}", urllib.parse.quote(queue))
    out = parse_schedule(json.loads(fetch(url, timeout=15)), queue)
    out["queue"] = queue
    return out


def schedule_summary(sched, tz):
    """Planned state right now and the next change, computed on every request (the cache is 15 min)."""
    if not sched:
        return None
    now = datetime.now(tz)
    today = now.date()
    days = sched["days"]
    segs, known = [], []
    for off in (0, 1):
        d = today + timedelta(days=off)
        periods = days.get(d.isoformat())
        if periods is None:
            break
        known.append(d)
        base = datetime(d.year, d.month, d.day, tzinfo=tz)
        for a, b in periods:
            s, e = base + timedelta(minutes=a), base + timedelta(minutes=b)
            if segs and segs[-1][1] == s:   # outage continues past midnight
                segs[-1][1] = e
            else:
                segs.append([s, e])
    res = {"queue": sched.get("queue"), "approved": sched.get("approved"),
           "today": days.get(today.isoformat()),
           "tomorrow": days.get((today + timedelta(days=1)).isoformat()),
           "known": bool(known), "planned_off": False, "next": None}
    if not known:
        return res
    last_known_end = datetime(known[-1].year, known[-1].month, known[-1].day, tzinfo=tz) + timedelta(days=1)
    cur = next((s for s in segs if s[0] <= now < s[1]), None)
    if cur:
        res["planned_off"] = True
        res["next"] = {"type": "on", "at": cur[1].isoformat(),
                       "uncertain": cur[1] >= last_known_end}   # tomorrow not published yet
    else:
        nxt = next((s for s in segs if s[0] > now), None)
        if nxt:
            res["next"] = {"type": "off", "at": nxt[0].isoformat(), "until": nxt[1].isoformat(),
                           "uncertain": nxt[1] >= last_known_end}
    return res


# --------------------------------------------------------------------------- air-raid alerts

UBILLING_URL = "https://ubilling.net.ua/aerialalerts/"
_raid_state = {"active": None, "ended_at": None, "started_at": None, "log": []}  # log: [[start, end|None], ...]


def get_air_raid(cfg):
    a = cfg.get("air_raid") or {}
    if not a.get("enabled", True):
        return None
    provider = a.get("provider", "ubilling")
    region = a.get("region", "")
    partial = False
    since = None
    if provider == "alerts.in.ua":
        if not a.get("token"):
            raise ValueError("air_raid.token is required for alerts.in.ua")
        url = (f"https://api.alerts.in.ua/v1/iot/active_air_raid_alerts/{int(a.get('uid', 13))}.json?"
               + urllib.parse.urlencode({"token": a["token"]}))
        code = fetch(url, timeout=10).decode().strip().strip('"')
        active, partial = code in ("A", "P"), code == "P"
    else:
        states = json.loads(fetch(a.get("url") or UBILLING_URL, timeout=10)).get("states", {})
        st = states.get(region)
        if st is None:
            raise ValueError(f"region {region!r} not found; known: {', '.join(sorted(states))[:300]}")
        active = bool(st.get("alertnow"))
        if active and st.get("changed"):
            try:
                tz = ZoneInfo(cfg["timezone"])
                since = datetime.strptime(st["changed"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=tz).isoformat()
            except ValueError:
                since = None
    now = datetime.now(timezone.utc)
    log_ = _raid_state["log"]
    if active and not _raid_state["active"]:
        _raid_state["started_at"] = since or now.isoformat()
        if not (log_ and log_[-1][1] is None):
            log_.append([_raid_state["started_at"], None])
    if _raid_state["active"] and not active:
        _raid_state["ended_at"] = now.isoformat()
        if log_ and log_[-1][1] is None:
            log_[-1][1] = _raid_state["ended_at"]
    _raid_state["active"] = active
    day_ago = (now - timedelta(hours=24)).isoformat()
    _raid_state["log"] = [x for x in log_ if x[1] is None or _utc(x[1]) >= day_ago][-20:]
    return {"region": a.get("label") or region, "active": active, "partial": partial,
            "since": since or (_raid_state["started_at"] if active else None),
            "ended_at": None if active else _raid_state["ended_at"],
            "last_24h": _raid_state["log"]}


def _utc(iso):
    """ISO time with any offset -> comparable UTC ISO string."""
    return datetime.fromisoformat(iso).astimezone(timezone.utc).isoformat()


# --------------------------------------------------------------------------- HTTP

def get_tablet():
    """This tablet's own battery, from the kernel files (readable in Termux on the Tab S5e).
    None where they don't exist, e.g. when the dashboard runs on a PC."""
    base = "/sys/class/power_supply/"

    def read(name):
        with open(base + name) as f:
            return f.read().strip()

    try:
        pct = int(read("battery/capacity"))
    except (OSError, ValueError):
        return None
    out = {"pct": pct, "status": None, "temp": None, "plugged": None}
    try:
        out["status"] = read("battery/status").lower()       # charging / discharging / full / not charging
    except OSError:
        pass
    try:
        out["temp"] = int(read("battery/temp")) / 10
    except (OSError, ValueError):
        pass
    online = []
    for src in ("ac", "usb", "wireless"):
        try:
            online.append(read(src + "/online") == "1")
        except OSError:
            pass
    if online:
        out["plugged"] = any(online)
    return out


# --------------------------------------------------------------------------- notifications and apps

# Always-on notifications of the hub's own apps and of Android; never shown on the dashboard.
NOTIF_IGNORE = {"com.termux", "com.termux.boot", "com.github.catfriend1.syncthingfork", "com.tailscale.ipn",
                "de.ozerov.fully", "ua.ppsmonitor", "android", "com.android.systemui", "com.samsung.android.lool",
                "com.sec.android.app.launcher", "com.samsung.android.MtpApplication"}
APP_NAMES = {"org.telegram.messenger": "Telegram", "org.thunderdog.challegram": "Telegram X", "com.viber.voip": "Viber",
             "com.whatsapp": "WhatsApp", "com.google.android.gm": "Gmail", "com.microsoft.office.outlook": "Outlook",
             "com.samsung.android.email.provider": "Email", "com.samsung.android.messaging": "Messages",
             "com.google.android.apps.messaging": "Messages", "com.samsung.android.calendar": "Calendar",
             "com.google.android.calendar": "Calendar", "com.sec.android.app.clockpackage": "Clock",
             "com.android.vending": "Play Store", "com.google.android.youtube": "YouTube",
             "com.facebook.orca": "Messenger", "com.instagram.android": "Instagram", "com.discord": "Discord",
             "com.Slack": "Slack", "com.microsoft.teams": "Teams", "com.termux.api": "Home hub",
             "ua.gov.diia.app": "Дія", "com.ftband.mono": "monobank", "ua.privatbank.ap24": "Privat24",
             "com.github.catfriend1.syncthingfork": "Syncthing", "org.fdroid.fdroid": "F-Droid"}
PKG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")


def app_name(pkg):
    return APP_NAMES.get(pkg) or pkg.rsplit(".", 1)[-1].replace("_", " ").capitalize()


def get_notifications(cfg):
    """Current notifications from Termux:API (needs Notification access for Termux:API), newest first,
    without the always-on ones. None when not running on the tablet."""
    n = cfg.get("notifications") or {}
    if not n.get("enabled", True):
        return []
    try:
        out = subprocess.run(["termux-notification-list"], capture_output=True, text=True, timeout=15)
    except FileNotFoundError:
        return None
    items = json.loads(out.stdout or "[]")
    ignore = NOTIF_IGNORE | set(n.get("ignore") or [])
    seen, res = set(), []
    for it in sorted(items, key=lambda x: str(x.get("when") or ""), reverse=True):
        pkg = it.get("packageName") or ""
        title, text = (it.get("title") or "").strip(), (it.get("content") or "").strip()
        if pkg in ignore or not (title or text) or (pkg, title, text) in seen:
            continue
        seen.add((pkg, title, text))
        res.append({"package": pkg, "app": app_name(pkg), "title": title[:200], "text": text[:400],
                    "when": it.get("when")})
    return res[: int(n.get("max", 6))]


_launchers = {"at": 0.0, "map": {}}


def launcher_component(pkg):
    """pkg/activity of an app's launcher entry (Termux may list them with --user 0)."""
    if pkg not in _launchers["map"] and time.time() - _launchers["at"] > 60:
        _launchers["at"] = time.time()
        try:
            out = subprocess.run(["cmd", "package", "query-activities", "--user", "0", "--brief",
                                  "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER"],
                                 capture_output=True, text=True, timeout=20).stdout
            m = {}
            for line in out.splitlines():
                line = line.strip()
                if "/" in line and " " not in line:
                    m.setdefault(line.split("/", 1)[0], line)
            _launchers["map"] = m
        except (OSError, subprocess.SubprocessError):
            pass
    return _launchers["map"].get(pkg)


def open_app(cfg, target=None, pkg=None):
    if target:
        pkg = (cfg.get("apps") or {}).get(target)
    if not pkg or not PKG_RE.match(pkg):
        return False
    comp = launcher_component(pkg)
    if not comp:
        return False
    r = subprocess.run(["am", "start", "-n", comp], capture_output=True, text=True, timeout=20)
    ok = r.returncode == 0 and "Error" not in (r.stdout + r.stderr)
    if not ok:
        log(f"open {pkg} failed: {(r.stdout + r.stderr).strip()[:200]}")
    return ok


CONFIG = None
CACHES = {"weather": Cached(get_weather), "rates": Cached(get_rates), "calendar": Cached(get_calendar),
          "station": Cached(get_station), "schedule": Cached(get_schedule), "air_raid": Cached(get_air_raid),
          "notifications": Cached(get_notifications)}


def build_payload():
    if CONFIG.reload_if_changed():
        for c in CACHES.values():
            c.reset()
        log("config (re)loaded")
    cfg = CONFIG.data
    ttl = cfg["refresh_minutes"]
    try:
        page_version = int(os.path.getmtime(INDEX))
    except OSError:
        page_version = 0
    tz = ZoneInfo(cfg["timezone"])
    schedule = CACHES["schedule"].get(cfg, ttl["schedule"])
    schedule["summary"] = schedule_summary(schedule["data"], tz)
    return {
        "server_time": datetime.now(tz).isoformat(),
        "page_version": page_version,
        "config": {k: cfg[k] for k in ("lang", "timezone", "location", "night")},
        "weather": CACHES["weather"].get(cfg, ttl["weather"]),
        "rates": CACHES["rates"].get(cfg, ttl["rates"]),
        "calendar": CACHES["calendar"].get(cfg, ttl["calendar"]),
        "station": CACHES["station"].get(cfg, ttl["station"]),
        "schedule": schedule,
        "air_raid": CACHES["air_raid"].get(cfg, ttl["air_raid"]),
        "station_history": {"slot_seconds": StationHistory.SLOT, "rows": HISTORY.rows()},
        "tablet": get_tablet(),
        "notifications": CACHES["notifications"].get(cfg, ttl["notifications"]),
    }


# --------------------------------------------------------------------------- background

def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        return
    HISTORY.load(st.get("station_history"))
    if isinstance(st.get("air_raid_log"), list):
        _raid_state["log"] = st["air_raid_log"]


def save_state():
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"station_history": HISTORY.rows(), "air_raid_log": _raid_state["log"]}, f)
        os.replace(tmp, STATE_FILE)
    except OSError as e:
        log(f"saving state failed: {e}")


def sampler():
    """Keeps the station history and the alert log going even when no page is open."""
    n = 0
    while True:
        try:
            build_payload()
        except Exception as e:  # never let the sampler die
            log(f"sampler: {e}")
        n += 1
        if n % 10 == 0:
            save_state()
        time.sleep(60)


class Handler(BaseHTTPRequestHandler):
    server_version = "HomeHubDashboard/1.0"

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            if path in ("/", "/index.html"):
                with open(INDEX, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            elif path == "/api/data":
                body = json.dumps(build_payload(), ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            elif path == "/api/notifications":
                cfg = CONFIG.data   # config reloads happen in build_payload, which also clears the caches
                body = json.dumps(CACHES["notifications"].get(cfg, cfg["refresh_minutes"]["notifications"]),
                                  ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            elif path == "/healthz":
                self._send(200, b"ok", "text/plain")
            else:
                self._send(404, b"not found", "text/plain")
        except Exception as e:
            log(f"error serving {path}: {e}")
            self._send(500, f"error: {e}".encode(), "text/plain")

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            if path != "/api/open":
                self._send(404, b"not found", "text/plain")
                return
            n = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
            ok = open_app(CONFIG.data, target=req.get("target"), pkg=req.get("package"))
            self._send(200 if ok else 404, b"ok" if ok else b"cannot open", "text/plain")
        except Exception as e:
            log(f"error serving {path}: {e}")
            self._send(500, f"error: {e}".encode(), "text/plain")

    def log_message(self, fmt, *args):  # keep the log quiet
        pass


def main():
    global CONFIG
    ap = argparse.ArgumentParser(description="Home hub dashboard server")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--port", type=int)
    ap.add_argument("--bind")
    ap.add_argument("--dump", action="store_true", help="print /api/data once and exit (for testing)")
    a = ap.parse_args()
    CONFIG = Config(a.config)
    try:
        ZoneInfo(CONFIG.data["timezone"])
    except Exception:
        sys.exit(f"Time zone {CONFIG.data['timezone']!r} not found. Install the time-zone "
                 "database with:  pip install tzdata")
    if a.dump:
        print(json.dumps(build_payload(), ensure_ascii=False, indent=2))
        return
    bind = a.bind or CONFIG.data["bind"]
    port = a.port or int(CONFIG.data["port"])
    load_state()
    # runit stops services with SIGTERM: turn it into a normal exit so the state gets saved
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    threading.Thread(target=sampler, daemon=True).start()
    httpd = ThreadingHTTPServer((bind, port), Handler)
    log(f"dashboard on http://{'localhost' if bind in ('127.0.0.1', '0.0.0.0') else bind}:{port}  (config: {a.config})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        save_state()


if __name__ == "__main__":
    main()
