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

## How the BLUETTI data gets here
Station data comes from [PPSMonitor](https://github.com/OddGentleman/PPSMonitor), a separate project, running on the same tablet. There is no ESP32 in this setup.

```
BLUETTI ──Bluetooth──► PPSMonitor app on the tablet ──HTTP :8765──► dashboard/server.py ──► wall screen, bot
```

1. PPSMonitor holds the Bluetooth link to the BLUETTI (including the encrypted firmware) and keeps it alive in its background monitoring service.
2. With **Share station data with other devices** turned on in its settings, it serves read-only `GET /status` and `GET /power-history` on port 8765, in the same JSON format as the PPS Monitor ESP32 (see [Share readings on the network](https://github.com/OddGentleman/PPSMonitor/blob/main/docs/android.md#share-readings-on-the-network)).
3. `dashboard/server.py` polls `power.status_url` (`http://127.0.0.1:8765/status` in `config.example.json`) and uses `battery`, `grid_present`, `remaining_minutes`, `time_to_full_minutes`, `input_watts`, `output_watts`, `charging`, `stale` and a few more. It keeps its own 24-hour chart, and the bot reads the station from the dashboard server.
4. `hubctl health` checks that `:8765/status` answers; if it does not, sharing or background monitoring is off in PPSMonitor.

Because the format is the ESP32's, `status_url` can point at a PPS Monitor ESP32 instead, and other phones with PPSMonitor can use the tablet (`<tablet address>:8765`) as their ESP32 address.

## Storage
The tablet's internal storage is nearly full, so it keeps only the apps, Termux and this repository there. Music for Navidrome and the Syncthing backups go on a high-endurance 64 GB microSD card (`/storage/XXXX-XXXX/Music`, `/storage/XXXX-XXXX/Backups/...`). `termux/setup.sh` points Navidrome at the card, and the bot and `hubctl health` watch the free space on both and report a missing card. See [GUIDE.md, 6.0](GUIDE.md#60-storage-plan-the-microsd-card).

Copy `dashboard/config.example.json` and `bot/config.example.json` to `config.json` and fill them in; those files hold secrets and are ignored by Git.
