# Home hub (Galaxy Tab S5e)

A retired Galaxy Tab S5e (10.5" 2560×1600 Super AMOLED, Android 11 / One UI 3.1, no more security updates) running at home 24/7 as a wall panel and small server. This folder is the source of truth for
everything that runs on it. It reaches the tablet through a Syncthing **Send Only** folder ("Hub"),
which appears there as `/storage/emulated/0/Hub` (`~/storage/shared/Hub` in Termux) on the tablet.
**Edit here, never on the tablet**: Syncthing pushes saved files within about a minute.

## What runs on the tablet
| Piece | Where | Notes |
|---|---|---|
| Dashboard server | `dashboard/server.py` + `index.html`, Termux service `dashboard`, `127.0.0.1:8080` | Shown full-screen by Fully Kiosk. Also records the 24 h station chart (a sampler thread runs every minute). Reloads `config.json` and the page automatically on change. |
| Telegram bot | `bot/bot.py`, service `hub-bot` | Commands `/status /rate /power /alert`; alert loop. Gets rate, power and air-raid data from the dashboard's `/api/data`. |
| Navidrome | Termux package, service `navidrome`, port 4533 | Config `~/.config/navidrome/navidrome.toml` on the tablet. Music in `/storage/XXXX-XXXX/Music` on the microSD card (`setup.sh` picks the card; internal `/storage/emulated/0/Music` without one). |
| PPSMonitor | Android app (`C:\Users\Oleksandr\source\repos\PPSMonitor`) | Holds the Bluetooth link to the BLUETTI; *share on the network* serves `:8765/status` and `/power-history`. |
| SSH | service `sshd`, port 8022 | How Claude Code reaches the tablet. |
| Syncthing-Fork, Tailscale, Fully Kiosk | Android apps | Configured by hand (see GUIDE.md). Don't change their settings without asking. |

Storage: internal storage is nearly full, so only the apps, Termux and the Hub folder live there. Music and the Syncthing backups (`Backups/...`) live on a 64 GB microSD card at `/storage/XXXX-XXXX` (`hubctl health` shows it; Termux cannot list `/storage` itself, so the scripts read `/proc/self/mounts`). Syncthing-Fork writes to the card (All files access); Termux can only read it. The bot (`storage_path`, `card_path: "auto"`) and `hubctl health` report both and alert when either is nearly full or the card disappears.

Setup and service definitions: `termux/setup.sh`, which is safe to re-run. Maintenance entry point on the tablet: `termux/hubctl.sh`, installed as `hubctl`.

## Data sources (all keyless)
- Weather: Open-Meteo. Rates: NBU `bank.gov.ua/NBU_Exchange/exchange_site`. Calendars: iCal URLs in the config.
- Power station: no ESP32. The PPSMonitor Android app on the tablet reads the BLUETTI over Bluetooth (encrypted firmware) and serves the ESP32-format `GET http://127.0.0.1:8765/status` (fields `battery`, `grid_present`, `remaining_minutes`, `input_watts`, `output_watts`, `charging`, `stale`). Firmware and Android app source: `C:\Users\Oleksandr\source\repos\PPSMonitor`.
- Outage schedule: `https://be-svitlo.oe.if.ua/schedule-by-queue?queue=4.2` (Prykarpattiaoblenergo). `parse_schedule()` mirrors `OutageSchedule.parse()` in PPSMonitor.
- Air-raid alerts: `https://ubilling.net.ua/aerialalerts/` (default), or alerts.in.ua with a token.

## Reaching the tablet
- `ssh home-tab <command>`. The host alias lives in `~/.ssh/config` (Tailscale MagicDNS name, port 8022, key auth).
- `ssh home-tab hubctl status | health | logs <svc> [n] | restart <svc|all> | update | dashboard-test | bot-test`
- USB fallback: `& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" ...` (adb is not on PATH).

## Testing on this PC before it syncs
- `pip install tzdata` is needed once on Windows (zoneinfo has no system database).
- Dashboard data: `python dashboard/server.py --config <file> --dump`. Serve it with `--port 8099` and screenshot it with headless Edge at **1280×800** (the tablet in landscape; 800×1280 for portrait):
  `msedge --headless=new --window-size=1280,800 --force-device-scale-factor=2 --virtual-time-budget=8000 --screenshot=<png> http://127.0.0.1:8099/` (use a fresh `--user-data-dir` each run).
- Bot: `python bot/bot.py --config <file> --dry-run` prints every reply and one round of checks, and sends nothing.
- Mock what the PC can't reach: an ESP32 `/status` file served with `python -m http.server`; a `file:///` URL for `power.schedule_url`; a small fake Syncthing REST server.

## Rules
- **Ask first** before: `hubctl update`, restarting services, rebooting the tablet, changing PPSMonitor settings on the tablet, anything touching Tailscale, Syncthing or Fully Kiosk settings, and any change to `navidrome.toml`. Read-only checks (`status`, `health`, `logs`, `*-test`) need no confirmation.
- **Never** delete or move anything under `Backups` or `Music` (on the card or in `/storage/emulated/0`), and never format or unmount the card, and never open router ports or set `bind` to a public address.
- Keep the Python **standard-library only** (Termux, no pip dependencies besides `tzdata`).
- `dashboard/config.json` and `bot/config.json` hold secrets (calendar URLs, bot token, Syncthing API key). Don't print them in full, and keep them out of git.
- Dashboard page: keep the pure-black background, the pixel shift and the night mode (OLED burn-in). Sizes are in `rem` with `html { font-size: 1vh }`, laid out for 1280×800 CSS px (16:10 landscape); portrait only shrinks the root size and stacks the columns. Check both after layout changes.
- The dashboard server keeps a 24 h station history and the air-raid log in `~/.local/state/home-hub-dashboard.json` (override with `HUB_DASHBOARD_STATE` when testing).
- IDE lint warnings about cognitive complexity and nested ternaries are noise here. Don't refactor for them.
