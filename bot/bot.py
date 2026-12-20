#!/usr/bin/env python3
"""
Home hub - Telegram bot (runs in Termux on the Galaxy Tab S5e).

Commands:  /status  /rate  /power  /alert  /help
Alerts:    tablet too hot, storage or microSD card almost full, card missing, Navidrome / dashboard down,
           Syncthing folder error, backup stale (its source device not seen for N hours), grid lost / restored,
           air-raid alert / all clear, power-station battery levels.

Standard library only. Reads rate / power / air-raid data from the dashboard server
(http://127.0.0.1:8080/api/data), so it needs no extra configuration for those.

Run:  python bot.py                     (uses config.json next to this file)
      python bot.py --dry-run           print every command's reply and one round of checks, send nothing
"""
import argparse
import html
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.expanduser("~/.local/state/hub-bot.json")

DEFAULTS = {
    "token": "",
    "allowed_chat_ids": [],
    "lang": "uk",
    "dashboard_url": "http://127.0.0.1:8080/api/data",
    "navidrome_url": "http://127.0.0.1:4533",
    "storage_path": "/storage/emulated/0",
    "card_path": "auto",
    "syncthing": {"url": "https://127.0.0.1:8384", "api_key": "", "stale_hours": 48,
                  "stale_hours_per_folder": {}, "ignore_folders": []},
    "checks": {"interval_minutes": 5, "fast_interval_seconds": 30, "temp_alert_c": 42,
               "temp_clear_c": 38, "disk_alert_percent": 90, "disk_alert_free_gb": 1, "service_fail_checks": 2},
    "notify": {"temperature": True, "disk": True, "services": True, "backup": True,
               "grid": True, "air_raid": True, "station_battery_levels": [20]},
}

T = {
    "uk": {
        "help": ("<b>Домашній хаб</b>\n/status — стан планшета, сервісів і резервних копій\n"
                 "/rate — курс НБУ\n/power — станція, світло і графік\n/alert — повітряна тривога\n/help — ця довідка"),
        "denied": "Немає доступу. Ваш chat id: <code>{id}</code> — додайте його в allowed_chat_ids.",
        "up": "працює", "uptime": "увімкнено", "batt": "Батарея", "storage": "Внутрішня пам'ять", "card": "Карта пам'яті",
        "used": "зайнято", "free": "вільно", "unknown": "невідомо", "online": "на зв'язку",
        "ago": "тому", "never": "ніколи", "stale": "застаріла", "sync": "Syncthing",
        "no_key": "немає api_key у конфігурації", "error": "помилка", "need": "очікує файлів",
        "local_changes": "локальні зміни", "d": "д", "h": "год", "m": "хв",
        "rate": "Курс НБУ", "from": "з", "no_data": "немає даних",
        "station": "Станція", "left": "залишилось", "to_full": "повна через", "grid_on": "⚡ Світло є",
        "grid_off": "🔌 Світла нема", "grid_unk": "Мережа: невідомо", "planned": "за графіком",
        "next_off": "Відключення о", "next_on": "Увімкнення о", "in": "через", "tomorrow": "завтра",
        "no_out": "Відключень не заплановано", "tomorrow_unk": "графік на завтра ще не опубліковано",
        "today": "Сьогодні", "queue": "черга", "raid_on": "🚨 <b>Повітряна тривога</b>",
        "raid_part": "🚨 <b>Тривога в частині області</b>", "raid_off": "✅ Відбій тривоги",
        "raid_none": "Тривоги немає", "since": "з",
        "a_hot": "🌡 Планшет перегрівається: {t:.1f} °C", "a_cool": "🌡 Температура в нормі: {t:.1f} °C",
        "a_disk": "💾 {n} майже заповнена: {p}% зайнято, {g:.1f} ГБ вільно",
        "a_disk_ok": "💾 {n}: {p}% зайнято, {g:.1f} ГБ вільно, в нормі",
        "no_card": "не знайдено",
        "a_card_gone": "💾 Карту пам'яті не знайдено: резервні копії й музика на ній недоступні",
        "a_card_back": "💾 Карта пам'яті знову на місці",
        "a_down": "❌ {svc} не відповідає", "a_back": "✅ {svc} знову працює",
        "a_stale": "🗄 Резервна копія «{f}» застаріла: {who} не з'являвся {ago}",
        "a_fresh": "🗄 Резервна копія «{f}» знову оновлюється",
        "a_ferr": "⚠️ Syncthing: помилка в папці «{f}» ({s})", "a_fok": "✅ Syncthing: папка «{f}» в порядку",
        "a_batt": "🔋 Заряд станції {p}%", "station_down": "станція (дані)",
    },
    "en": {
        "help": ("<b>Home hub</b>\n/status — tablet, services and backups\n/rate — NBU rate\n"
                 "/power — station, grid and outage schedule\n/alert — air-raid alert\n/help — this help"),
        "denied": "Not authorised. Your chat id: <code>{id}</code> — add it to allowed_chat_ids.",
        "up": "up", "uptime": "up", "batt": "Battery", "storage": "Internal storage", "card": "microSD card",
        "used": "used", "free": "free", "unknown": "unknown", "online": "online",
        "ago": "ago", "never": "never", "stale": "stale", "sync": "Syncthing",
        "no_key": "no api_key in config", "error": "error", "need": "files pending",
        "local_changes": "local changes", "d": "d", "h": "h", "m": "min",
        "rate": "NBU rate", "from": "from", "no_data": "no data",
        "station": "Station", "left": "left", "to_full": "full in", "grid_on": "⚡ Power on",
        "grid_off": "🔌 Power off", "grid_unk": "Grid: unknown", "planned": "by schedule",
        "next_off": "Outage at", "next_on": "Power back at", "in": "in", "tomorrow": "tomorrow",
        "no_out": "No outages planned", "tomorrow_unk": "tomorrow's schedule not yet published",
        "today": "Today", "queue": "queue", "raid_on": "🚨 <b>Air-raid alert</b>",
        "raid_part": "🚨 <b>Alert in part of the region</b>", "raid_off": "✅ All clear",
        "raid_none": "No alert", "since": "since",
        "a_hot": "🌡 Tablet is overheating: {t:.1f} °C", "a_cool": "🌡 Temperature back to normal: {t:.1f} °C",
        "a_disk": "💾 {n} almost full: {p}% used, {g:.1f} GB free",
        "a_disk_ok": "💾 {n} OK: {p}% used, {g:.1f} GB free",
        "no_card": "not found",
        "a_card_gone": "💾 microSD card not found: backups and music on it are unavailable",
        "a_card_back": "💾 microSD card is back",
        "a_down": "❌ {svc} is not responding", "a_back": "✅ {svc} is back",
        "a_stale": "🗄 Backup “{f}” is stale: {who} not seen for {ago}",
        "a_fresh": "🗄 Backup “{f}” is updating again",
        "a_ferr": "⚠️ Syncthing: folder “{f}” has an error ({s})", "a_fok": "✅ Syncthing: folder “{f}” is OK",
        "a_batt": "🔋 Station charge {p}%", "station_down": "station (data)",
    },
}


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, file=sys.stderr, flush=True)


def esc(s):
    return html.escape(str(s), quote=False)


# --------------------------------------------------------------------------- config / state

class Config:
    def __init__(self, path):
        self.path, self.mtime, self.data = path, None, None
        self.reload()

    def reload(self):
        m = os.path.getmtime(self.path)
        if m == self.mtime:
            return False
        with open(self.path, encoding="utf-8") as f:
            user = json.load(f)
        cfg = json.loads(json.dumps(DEFAULTS))
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
        cfg["allowed_chat_ids"] = [int(x) for x in cfg["allowed_chat_ids"]]
        self.data, self.mtime = cfg, m
        return True


def load_state():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, STATE_PATH)


# --------------------------------------------------------------------------- HTTP

def http(url, timeout=10, headers=None, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "home-hub-bot/1.0", **(headers or {})})
    ctx = None
    if url.startswith("https://") and urllib.parse.urlparse(url).hostname in ("127.0.0.1", "localhost"):
        ctx = ssl._create_unverified_context()   # Syncthing's GUI uses a self-signed certificate
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return r.status, r.read()


def get_json(url, timeout=10, headers=None):
    return json.loads(http(url, timeout, headers)[1])


def parse_time(s):
    """ISO time from Syncthing / the dashboard (Go may send 9 fractional digits)."""
    if not s:
        return None
    s = re.sub(r"(\.\d{6})\d+", r"\1", s.replace("Z", "+00:00"))
    try:
        t = datetime.fromisoformat(s)
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return None if t.year < 2000 else t


# --------------------------------------------------------------------------- tablet and services

def phone_battery():
    try:   # needs the Termux:API app + `pkg install termux-api`
        out = subprocess.run(["termux-battery-status"], capture_output=True, text=True, timeout=15)
        d = json.loads(out.stdout)
        return {"temp": d.get("temperature"), "pct": d.get("percentage"),
                "status": d.get("status"), "plugged": d.get("plugged")}
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    try:   # fallback: kernel files (not readable on every device)
        base = "/sys/class/power_supply/battery/"
        with open(base + "temp") as f:
            temp = int(f.read().strip()) / 10
        pct = None
        if os.path.exists(base + "capacity"):
            with open(base + "capacity") as f:
                pct = int(f.read().strip())
        return {"temp": temp, "pct": pct, "status": None, "plugged": None}
    except (OSError, ValueError):
        return None


def usage(path):
    try:
        u = shutil.disk_usage(path)
        return {"pct": round(u.used * 100 / u.total), "free_gb": u.free / 1e9}
    except (OSError, ZeroDivisionError):
        return None


CARD_NAME = re.compile(r"[0-9A-F]{4}-[0-9A-F]{4}")


def find_card():
    """The microSD card's root, e.g. /storage/1A2B-3C4D, or None when no card is mounted.
    Read from the mount table: apps such as Termux may not list /storage itself."""
    names = []
    try:
        with open("/proc/self/mounts", encoding="utf-8", errors="replace") as f:
            names = [p[len("/storage/"):] for line in f for p in line.split()[1:2] if p.startswith("/storage/")]
    except OSError:
        pass
    try:
        names += os.listdir("/storage")
    except OSError:
        pass
    names = sorted({n for n in names if CARD_NAME.fullmatch(n)})
    return "/storage/" + names[0] if names else None


def disks(cfg):
    """[(key, usage or None)]: internal storage, then the microSD card unless card_path is ""
    ("auto" finds the card; usage None means it is missing)."""
    out = [("storage", usage(cfg["storage_path"]))]
    want = cfg.get("card_path") or ""
    if want:
        path = find_card() if want == "auto" else want
        out.append(("card", usage(path) if path else None))
    return out


def uptime_s():
    try:
        with open("/proc/uptime") as f:
            return float(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def is_up(url):
    try:
        return http(url, timeout=6)[0] == 200
    except (OSError, ValueError):   # URLError is an OSError
        return False


def services(cfg):
    p = urllib.parse.urlparse(cfg["dashboard_url"])
    return {"Dashboard": is_up(f"{p.scheme}://{p.netloc}/healthz"),
            "Navidrome": is_up(cfg["navidrome_url"].rstrip("/") + "/ping")}


def syncthing(cfg):
    s = cfg["syncthing"]
    if not s.get("api_key"):
        return None
    base, hdr = s["url"].rstrip("/"), {"X-API-Key": s["api_key"]}
    g = lambda p: get_json(base + p, 10, hdr)   # noqa: E731
    my = g("/rest/system/status")["myID"]
    names = {d["deviceID"]: d.get("name") or d["deviceID"][:7] for d in g("/rest/config/devices")}
    stats = g("/rest/stats/device")
    conns = g("/rest/system/connections").get("connections", {})
    now = datetime.now(timezone.utc)
    out = []
    for f in g("/rest/config/folders"):
        if f["id"] in s["ignore_folders"] or f.get("paused"):
            continue
        st = g("/rest/db/status?folder=" + urllib.parse.quote(f["id"]))
        remotes = [d["deviceID"] for d in f.get("devices", []) if d["deviceID"] != my]
        connected = [names.get(d, d[:7]) for d in remotes if conns.get(d, {}).get("connected")]
        seen = [(parse_time(stats.get(d, {}).get("lastSeen")), names.get(d, d[:7])) for d in remotes]
        seen = [x for x in seen if x[0]]
        last, who = max(seen) if seen else (None, ", ".join(names.get(d, d[:7]) for d in remotes) or "?")
        hours = 0.0 if connected else ((now - last).total_seconds() / 3600 if last else None)
        limit = float(s["stale_hours_per_folder"].get(f["id"], s["stale_hours"]))
        bad = (st.get("state") == "error" or bool(st.get("error")) or (st.get("errors") or 0) > 0
               or (st.get("pullErrors") or 0) > 0)
        out.append({"id": f["id"], "label": f.get("label") or f["id"], "state": st.get("state", "?"),
                    "error": bad, "need": st.get("needFiles", 0),
                    "local": st.get("receiveOnlyTotalItems", 0),
                    "connected": connected, "who": connected[0] if connected else who,
                    "hours": hours, "limit": limit,
                    "stale": bool(remotes) and not connected and (hours is None or hours > limit)})
    return out


def dashboard(cfg):
    return get_json(cfg["dashboard_url"], timeout=20)


# --------------------------------------------------------------------------- formatting

def ago(hours, L):
    if hours is None:
        return L["never"]
    m = int(hours * 60)
    if m < 60:
        return f"{m} {L['m']}"
    if hours < 48:
        return f"{int(hours)} {L['h']}"
    return f"{int(hours // 24)} {L['d']}"


def dur(minutes, L):
    minutes = max(0, int(round(minutes)))
    h, m = divmod(minutes, 60)
    return f"{h} {L['h']} {m} {L['m']}" if h else f"{m} {L['m']}"


def hhmm(iso):
    t = parse_time(iso)
    return t.astimezone().strftime("%H:%M") if t else "?"


def cmd_status(cfg, L):
    lines = ["<b>📟 Tab S5e</b>"]
    up = uptime_s()
    if up:
        lines[0] += f" · {L['uptime']} {ago(up / 3600, L)}"
    b = phone_battery()
    if b and b.get("temp") is not None:
        extra = f" · {b['pct']}%" if b.get("pct") is not None else ""
        extra += f" · {b['plugged'].replace('PLUGGED_', '')}" if b.get("plugged") and b["plugged"] != "UNPLUGGED" else ""
        lines.append(f"🌡 {L['batt']}: {b['temp']:.1f} °C{extra}")
    else:
        lines.append(f"🌡 {L['batt']}: {L['unknown']}")
    for key, d in disks(cfg):
        if d:
            lines.append(f"💾 {L[key]}: {d['pct']}% {L['used']} · {d['free_gb']:.1f} GB {L['free']}")
        elif key == "card":
            lines.append(f"💾 {L['card']}: {L['no_card']}")
    svc = services(cfg)
    lines.append("  ".join(f"{'✅' if ok else '❌'} {name}" for name, ok in svc.items()))
    try:
        folders = syncthing(cfg)
        if folders is None:
            lines.append(f"🔄 {L['sync']}: {L['no_key']}")
        else:
            lines.append(f"🔄 {L['sync']}:")
            for f in folders:
                icon = "❌" if f["error"] else ("⚠️" if f["stale"] else "✅")
                peer = f"{f['who']}: {L['online']}" if f["connected"] else f"{f['who']}: {ago(f['hours'], L)} {L['ago']}"
                tail = []
                if f["stale"]:
                    tail.append(f"{L['stale']} &gt; {int(f['limit'])} {L['h']}")
                if f["error"]:
                    tail.append(L["error"])
                if f["need"]:
                    tail.append(f"{f['need']} {L['need']}")
                if f["local"]:
                    tail.append(f"{f['local']} {L['local_changes']}")
                lines.append(f"  {icon} {esc(f['label'])} — {esc(f['state'])} · {esc(peer)}"
                             + (f" ({', '.join(tail)})" if tail else ""))
    except Exception as e:
        lines.append(f"🔄 {L['sync']}: ❌ {esc(e)}")
    return "\n".join(lines)


def cmd_rate(cfg, L):
    d = dashboard(cfg)["rates"]
    if not d["data"]:
        return f"{L['rate']}: {L['no_data']} ({esc(d.get('error'))})"
    out = []
    for r in d["data"]:
        delta = r.get("delta")
        arrow = "" if delta is None else (f" ▲{delta:.4f}" if delta > 0 else f" ▼{-delta:.4f}" if delta < 0 else " •")
        line = f"💵 <b>{L['rate']} {r['cc']}/UAH</b>: {r['today']['rate']:.4f}{arrow}"
        if r.get("next"):
            nd = r["next"]["date"]
            line += f"\n   {L['from']} {nd[8:10]}.{nd[5:7]}: {r['next']['rate']:.4f} ({r['next']['delta']:+.4f})"
        out.append(line)
    return "\n".join(out)


def power_text(data, L):
    st, sch = data.get("station", {}), data.get("schedule", {})
    s, sm = st.get("data"), sch.get("summary")
    lines = []
    ok = s and not s.get("stale") and s.get("battery") is not None
    if ok:
        extra = []
        if s.get("charging") and (s.get("time_to_full_minutes") or 0) > 0:
            extra.append(f"{L['to_full']} {dur(s['time_to_full_minutes'], L)}")
        elif (s.get("remaining_minutes") or 0) > 0:
            extra.append(f"{L['left']} {dur(s['remaining_minutes'], L)}")
        if s.get("output_watts") is not None:
            extra.append(f"↓ {round(s['output_watts'])} W")
        if (s.get("input_watts") or 0) > 0:
            extra.append(f"↑ {round(s['input_watts'])} W")
        lines.append(f"🔋 <b>{L['station']}: {round(s['battery'])}%</b>" + (" · " + " · ".join(extra) if extra else ""))
    elif st.get("error") or s:
        lines.append(f"🔋 {L['station']}: {L['no_data']}")
    grid, tag = (s.get("grid_present") if ok else None), ""
    if grid is None and sm and sm.get("known"):
        grid, tag = not sm["planned_off"], f" ({L['planned']})"
    lines.append((L["grid_on"] if grid is True else L["grid_off"] if grid is False else L["grid_unk"]) + tag)
    if sm and sm.get("known"):
        nx = sm.get("next")
        if nx:
            at = parse_time(nx["at"])
            mins = (at - datetime.now(timezone.utc)).total_seconds() / 60
            lead = L["next_on"] if nx["type"] == "on" else L["next_off"]
            until = f"–{hhmm(nx['until'])}" if nx["type"] == "off" and nx.get("until") and not nx.get("uncertain") else ""
            day = f" ({L['tomorrow']})" if at.astimezone().date() != datetime.now().astimezone().date() else ""
            lines.append(f"🕒 {lead} <b>{hhmm(nx['at'])}{until}</b>{day} · {L['in']} {dur(mins, L)}"
                         + ("?" if nx.get("uncertain") else ""))
        else:
            lines.append(f"🕒 {L['no_out']}" + ("" if sm.get("tomorrow") else f" · {L['tomorrow_unk']}"))
        fmt = lambda ps: ", ".join(f"{a // 60:02d}:{a % 60:02d}–{b // 60:02d}:{b % 60:02d}" for a, b in ps) or "—"  # noqa: E731
        lines.append(f"📅 {L['today']} ({L['queue']} {esc(sm.get('queue'))}): {fmt(sm.get('today') or [])}")
        if sm.get("tomorrow") is not None:
            lines.append(f"📅 {L['tomorrow'].capitalize()}: {fmt(sm['tomorrow'])}")
    return "\n".join(lines)


def raid_text(data, L):
    a = (data.get("air_raid") or {}).get("data")
    if not a:
        return f"{L['raid_none']} ({L['no_data']})"
    if a["active"]:
        since = f" · {L['since']} {hhmm(a['since'])}" if a.get("since") else ""
        return f"{L['raid_part'] if a.get('partial') else L['raid_on']} · {esc(a['region'])}{since}"
    return f"{L['raid_none']} · {esc(a['region'])}"


COMMANDS = {
    "/status": cmd_status,
    "/rate": cmd_rate,
    "/power": lambda cfg, L: power_text(dashboard(cfg), L),
    "/alert": lambda cfg, L: raid_text(dashboard(cfg), L),
}


# --------------------------------------------------------------------------- alert checks

class Checker:
    def __init__(self, cfg_obj, send, state):
        self.c, self.send, self.state = cfg_obj, send, state
        self.state.setdefault("active", {})
        self.state.setdefault("fails", {})

    @property
    def cfg(self):
        return self.c.data

    @property
    def L(self):
        return T.get(self.cfg["lang"], T["en"])

    def flag(self, key, cond, msg_on, msg_off=None):
        """Send msg_on when `cond` becomes true, msg_off when it clears."""
        active = self.state["active"].get(key, False)
        if cond and not active:
            self.state["active"][key] = True
            self.send(msg_on)
        elif not cond and active:
            self.state["active"].pop(key, None)
            if msg_off:
                self.send(msg_off)

    def slow(self):
        cfg, L, n, ch = self.cfg, self.L, self.cfg["notify"], self.cfg["checks"]
        if n["temperature"]:
            b = phone_battery()
            if b and b.get("temp") is not None:
                t, hot = b["temp"], self.state["active"].get("hot", False)
                self.flag("hot", t >= ch["temp_alert_c"] if not hot else t > ch["temp_clear_c"],
                          L["a_hot"].format(t=t), L["a_cool"].format(t=t))
        if n["disk"]:
            for key, d in disks(cfg):
                if key == "card":
                    # Only once a card has been seen, so a hub without one stays quiet.
                    if d:
                        self.state["card_seen"] = True
                    if self.state.get("card_seen"):
                        self.flag("card_gone", d is None, L["a_card_gone"], L["a_card_back"])
                if d:
                    full = d["pct"] >= ch["disk_alert_percent"] or d["free_gb"] < ch["disk_alert_free_gb"]
                    msg = dict(n=L[key], p=d["pct"], g=d["free_gb"])
                    self.flag("disk" if key == "storage" else "disk:" + key, full,
                              L["a_disk"].format(**msg), L["a_disk_ok"].format(**msg))
        if n["services"]:
            for name, ok in services(cfg).items():
                fails = 0 if ok else self.state["fails"].get(name, 0) + 1
                self.state["fails"][name] = fails
                self.flag("svc:" + name, fails >= ch["service_fail_checks"],
                          L["a_down"].format(svc=name), L["a_back"].format(svc=name))
        if n["backup"]:
            try:
                for f in syncthing(cfg) or []:
                    self.flag("stale:" + f["id"], f["stale"],
                              L["a_stale"].format(f=esc(f["label"]), who=esc(f["who"]), ago=ago(f["hours"], L)),
                              L["a_fresh"].format(f=esc(f["label"])))
                    self.flag("ferr:" + f["id"], f["error"],
                              L["a_ferr"].format(f=esc(f["label"]), s=esc(f["state"])),
                              L["a_fok"].format(f=esc(f["label"])))
            except Exception as e:
                log(f"syncthing check failed: {e}")

    def fast(self):
        cfg, L, n = self.cfg, self.L, self.cfg["notify"]
        if not (n["grid"] or n["air_raid"] or n["station_battery_levels"]):
            return
        try:
            data = dashboard(cfg)
        except Exception as e:
            log(f"dashboard unreachable: {e}")
            return
        s = (data.get("station") or {}).get("data")
        ok = s and not s.get("stale") and s.get("battery") is not None
        if n["grid"] and ok and s.get("grid_present") is not None:
            g = bool(s["grid_present"])
            last, pending = self.state.get("grid"), self.state.get("grid_pending")
            if last is None:
                self.state["grid"] = g
            elif g != last:
                if pending == g:   # two readings in a row agree, like the PPS Monitor app
                    self.state["grid"], self.state["grid_pending"] = g, None
                    self.send(power_text(data, L))
                else:
                    self.state["grid_pending"] = g
            else:
                self.state["grid_pending"] = None
        if ok and n["station_battery_levels"]:
            soc = s["battery"]
            levels = sorted(int(x) for x in n["station_battery_levels"])
            announced = self.state.get("batt_announced", 101)
            reached = min((lv for lv in levels if soc <= lv), default=None)
            if reached is not None and reached < announced:
                self.state["batt_announced"] = reached
                self.send(L["a_batt"].format(p=round(soc)) + "\n" + power_text(data, L))
            elif announced != 101 and soc >= announced + 5:
                self.state["batt_announced"] = reached if reached is not None else 101
        a = (data.get("air_raid") or {}).get("data")
        if n["air_raid"] and a:
            self.flag("raid", a["active"], raid_text(data, L), f"{L['raid_off']} · {esc(a['region'])}")

    def run(self):
        ch = self.cfg["checks"]
        next_slow = 0.0
        while True:
            try:
                self.c.reload()
                if time.time() >= next_slow:
                    self.slow()
                    next_slow = time.time() + self.cfg["checks"]["interval_minutes"] * 60
                self.fast()
                save_state(self.state)
            except Exception as e:
                log(f"check failed: {type(e).__name__}: {e}")
            time.sleep(max(10, ch.get("fast_interval_seconds", 30)))


# --------------------------------------------------------------------------- Telegram

class Telegram:
    def __init__(self, token):
        self.base = f"https://api.telegram.org/bot{token}/"

    def call(self, method, http_timeout=15, **params):
        data = json.dumps(params).encode()
        try:
            return json.loads(http(self.base + method, http_timeout, {"Content-Type": "application/json"}, data)[1])
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            raise RuntimeError(f"{method}: HTTP {e.code} {body[:200]}") from None

    def send(self, chat_id, text):
        for i in range(0, len(text), 4000):   # Telegram limit is 4096 characters
            self.call("sendMessage", chat_id=chat_id, text=text[i:i + 4000], parse_mode="HTML",
                      disable_web_page_preview=True)


def main():
    ap = argparse.ArgumentParser(description="Home hub Telegram bot")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--dry-run", action="store_true", help="print replies and one round of checks; send nothing")
    a = ap.parse_args()
    c = Config(a.config)
    L = T.get(c.data["lang"], T["en"])

    if a.dry_run:
        for cmd, fn in COMMANDS.items():
            print(f"===== {cmd}")
            try:
                print(fn(c.data, L))
            except Exception as e:
                print(f"(failed: {type(e).__name__}: {e})")
        print("===== checks (would send):")
        ch = Checker(c, lambda m: print("  ->", m.replace("\n", "\n     ")), {})
        ch.slow()
        ch.fast()
        return

    if not c.data["token"] or not c.data["allowed_chat_ids"]:
        log("token and allowed_chat_ids are required in config.json (see the guide). "
            "Tip: set the token, send /start to the bot, and it replies with your chat id.")
        if not c.data["token"]:
            sys.exit(1)
    tg = Telegram(c.data["token"])

    def broadcast(text):
        for chat in c.data["allowed_chat_ids"]:
            try:
                tg.send(chat, text)
            except Exception as e:
                log(f"send to {chat} failed: {e}")

    try:
        tg.call("setMyCommands", commands=[{"command": k.lstrip("/"), "description": d} for k, d in (
            ("/status", "tablet, services, backups"), ("/rate", "NBU rate"),
            ("/power", "station, grid, outages"), ("/alert", "air-raid alert"), ("/help", "help"))])
    except Exception as e:
        log(f"setMyCommands failed: {e}")

    threading.Thread(target=Checker(c, broadcast, load_state()).run, daemon=True, name="checks").start()
    log("bot started")
    offset = None
    while True:
        try:   # long polling: Telegram holds the request up to 50 s until a message arrives
            params = {"timeout": 50, "allowed_updates": ["message"]}
            if offset:
                params["offset"] = offset
            r = tg.call("getUpdates", http_timeout=65, **params)
        except Exception as e:
            log(f"getUpdates failed: {e}")
            time.sleep(10)
            continue
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            msg = u.get("message") or {}
            chat = (msg.get("chat") or {}).get("id")
            text = (msg.get("text") or "").strip()
            if not chat or not text.startswith("/"):
                continue
            cmd = text.split()[0].split("@")[0].lower()
            L = T.get(c.data["lang"], T["en"])
            if chat not in c.data["allowed_chat_ids"]:
                if cmd == "/start":
                    tg.send(chat, L["denied"].format(id=chat))
                log(f"ignored {cmd} from chat {chat}")
                continue
            try:
                reply = COMMANDS[cmd](c.data, L) if cmd in COMMANDS else L["help"]
            except Exception as e:
                reply = f"❌ {esc(type(e).__name__)}: {esc(e)}"
            try:
                tg.send(chat, reply)
            except Exception as e:
                log(f"reply failed: {e}")


if __name__ == "__main__":
    main()
