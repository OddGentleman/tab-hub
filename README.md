# tab-hub
Turns a retired Android Tab into a home wall panel and server: an always-on dashboard (clock, weather, calendars, NBU rates, BLUETTI power and outage schedule, air-raid alerts), a Telegram bot, Navidrome music, and Syncthing backups over Tailscale. Python standard library only, running in Termux.

## Contents
| Path | What it is |
|---|---|
| [GUIDE.md](GUIDE.md) | Step-by-step setup: reset the tablet, Tailscale, Syncthing, Termux, dashboard, Navidrome, bot, maintenance |
| `dashboard/` | `server.py` (data from Open-Meteo, NBU, iCal, the station, outage schedule, air-raid alerts) and `index.html` (the wall screen, laid out for 16:10) |
| `bot/` | Telegram bot: `/status /rate /power /alert` and automatic alerts |
| `termux/` | `setup.sh` (services, boot) and `hubctl` (maintenance) |
| `CLAUDE.md`, `.claude/` | Instructions and the `/hub-checkup` command for maintaining the tablet with Claude Code |

Station data comes from the PPSMonitor Android app (a separate project) on the tablet, which shares its Bluetooth readings in the ESP32 `/status` format.

Copy `dashboard/config.example.json` and `bot/config.example.json` to `config.json` and fill them in; those files hold secrets and are ignored by Git.
