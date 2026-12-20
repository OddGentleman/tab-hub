# Galaxy Tab S5e home hub: setup guide

A retired **Galaxy Tab S5e** (10.5", 2560 × 1600 Super AMOLED, Android 11 / One UI 3.1) becomes a wall panel and a small home server. The big screen shows much more than a phone could: clock, weather for 24 hours and 7 days, the outage schedule for today **and** tomorrow, a 24-hour chart of the BLUETTI's charge and outages, USD and EUR rates, and your calendars, all in large type.

What the finished tablet does, all at the same time:

| Service | What it does for you | Where you reach it |
|---|---|---|
| **Tailscale** | Private VPN covering your home and all your devices: reach home from anywhere, browse through your home connection | Tailscale app on your devices |
| **Syncthing** | Backup hub that keeps copies of your PC folders and family phone photos at home, with old versions kept. It also delivers dashboard code and music to the tablet. | `http://home-tab:8384` |
| **PPSMonitor** | Your own app: holds the Bluetooth link to the BLUETTI and shares its readings on `:8765` | Dashboard, bot, your phone's PPSMonitor |
| **Dashboard** | Always-on wall display: clock, weather, calendars, NBU USD and EUR rates, **BLUETTI charge, grid status, next outage or restoration, today's and tomorrow's schedule, a 24-hour power chart**, and the **air-raid status** with a banner during alerts | On the tablet (Fully Kiosk) · `http://localhost:8080` |
| **Navidrome** | Your own music streaming server, a private Spotify for your own files | `http://home-tab:4533` + any Subsonic app |
| **Telegram bot** | `/status` `/rate` `/power` `/alert`, plus alerts: tablet too hot, backup stale, service down, grid lost or restored, air raid | Telegram, anywhere |
| **Claude Code** | Looks after the tablet from the PC over SSH: health checks, logs, updates, code changes | `/hub-checkup` in this folder |

```
                    ┌────────── Galaxy Tab S5e (on the wall or a stand, always charging) ──────┐
 your laptop/phone  │ Tailscale ── exit node + route to 192.168.1.0/24                         │
 anywhere ──────────┤ Syncthing ── receives: Hub (internal); Music, Backups (microSD card)     │
 (Tailscale)        │ PPSMonitor ── Bluetooth to the BLUETTI, shares /status on :8765          │
                    │ Termux ──┬─ dashboard server  :8080 (localhost only) ─► Fully Kiosk       │
                    │          ├─ Telegram bot  ──► reads the dashboard's /api/data            │
                    │          ├─ Navidrome         :4533                                      │
                    │          └─ SSH               :8022  ◄── Claude Code on the PC           │
                    └──────────────────────────────────────────────────────────────────────────┘
 Your PC: C:\Users\Oleksandr\source\repos\tab-hub  ──Syncthing──►  tablet: /storage/emulated/0/Hub
 BLUETTI ──Bluetooth──► PPSMonitor on the tablet (:8765/status) ──► dashboard: battery, grid, chart
```

> The PC folder is a clone of the `tab-hub` Git repository: `git clone https://github.com/OddGentleman/tab-hub C:\Users\Oleksandr\source\repos\tab-hub`. Its `.git` folder must not reach the tablet; 6.4 adds an ignore pattern for it.

**Time:** about 3–4 hours in total, spread over the parts below. Each part ends in a working state.

**You need:** the Tab S5e, its charger (15 W Samsung adapter or any USB-PD charger) and a USB-C cable (a right-angle one is neater), a tablet stand or wall mount, your Windows PC, and your router's admin login. A **high-endurance microSD card** (64 GB or more) for music and backups: needed if the tablet's internal storage is nearly full (see 6.0). Optional: a USB-C hub with Ethernet and power pass-through.

**Where to put it:** in landscape, visible from the room, **within about 10 m of the BLUETTI** with few walls between them (Bluetooth), out of direct sun and away from radiators.

**Ports used on the tablet:** 8080 dashboard (localhost only) · 8765 PPSMonitor station data · 4533 Navidrome · 8384 Syncthing GUI · 22000 Syncthing sync · 8022 SSH.

---

## Contents
1. [Part 1: Before the reset (back up, sign out)](#part-1-before-the-reset-back-up-sign-out)
2. [Part 2: Factory reset](#part-2-factory-reset)
3. [Part 3: First-time setup](#part-3-first-time-setup)
4. [Part 4: Prepare the tablet for 24/7 use](#part-4-prepare-the-tablet-for-247-use)
5. [Part 5: Tailscale](#part-5-tailscale)
6. [Part 6: Syncthing](#part-6-syncthing)
7. [Part 7: Termux and background services](#part-7-termux-and-background-services)
8. [Part 8: Dashboard](#part-8-dashboard)
9. [Part 9: Navidrome music server](#part-9-navidrome-music-server)
10. [Part 10: Telegram bot](#part-10-telegram-bot)
11. [Part 11: Claude Code as the tablet's maintainer](#part-11-claude-code-as-the-tablets-maintainer)
12. [Part 12: Final tests](#part-12-final-tests)
13. [Part 13: Maintenance and troubleshooting](#part-13-maintenance-and-troubleshooting)
14. [Bonus: doing it from the PC with ADB](#bonus-doing-it-from-the-pc-with-adb)

---

## Part 1: Before the reset (back up, sign out)

If the tablet is still signed in to accounts, do this part carefully. If you skip the sign-out steps, **Factory Reset Protection (FRP)** will ask for the old Google account after the reset.

### 1.1 Save anything that lives only on this tablet
- [ ] **Photos, downloads and documents:** check Google Photos says "Backup complete", or connect the tablet to the PC by USB and copy `DCIM`, `Pictures`, `Download` and `Documents`.
- [ ] **Apps with local data** (notes, drawing apps, games, authenticators): export or sync each one. Authenticator codes must be moved to your phone before the reset.
- [ ] **Messengers:** WhatsApp or Viber on the tablet: back up the chats in each app's settings. Telegram is cloud-based.
- [ ] **Everything else (optional):** Samsung **Smart Switch** for PC → *Backup*.
- [ ] **LTE model (SM-T725) only:** take out the SIM card.
- [ ] **Keyboard cover or Bluetooth keyboard:** unpair it if you'll use it elsewhere.

### 1.2 Sign out of accounts (prevents the FRP lock)
1. **Samsung account:** *Settings → tap your name at the top → Sign out* → enter your password. This also turns off *Find My Mobile*.
2. **Google account(s):** *Settings → Accounts and backup → Manage accounts* → tap each Google account → *Remove account*.
3. **Screen lock:** *Settings → Lock screen → Screen lock type → None* (enter your PIN to confirm).
4. Charge the tablet to at least 50%.

✅ **Done when:** *Manage accounts* shows no accounts, and you're not signed in to a Samsung account.

---

## Part 2: Factory reset

1. *Settings → General management → Reset → Factory data reset*.
2. Scroll down → **Reset** → (PIN, if you still have one) → **Delete all**.
3. The tablet reboots and wipes itself. This takes 5–15 minutes. Leave it on the charger.

> If you forgot to remove the Google account, the tablet will ask for its password after the reset ("Verify your account"). That's FRP. Enter the old account's credentials; afterwards you can remove it.

---

## Part 3: First-time setup

The tablet shows the welcome wizard. Choose:

| Screen | Choose |
|---|---|
| Language | English or Українська (the dashboard has its own language setting) |
| Wi-Fi | Your home network, **5 GHz** if you have one |
| Copy apps & data | **Don't copy** |
| Google sign-in | Use a **new, dedicated Google account** (e.g. `myhome.tab@gmail.com`) just for this device. You need it for the Play Store. Don't use your personal account: this tablet will have no screen lock and hangs on a wall. |
| Google services | Turn off *Back up to Google One*, *Location accuracy*, *Send usage & diagnostic data* |
| Screen lock | **Skip** (none) |
| Samsung account | **Skip** |
| Recommended apps | Untick everything |

Then:
1. *Settings → Software update → Download and install.* Repeat until it says the software is up to date (the last version is **Android 11, One UI 3.1**). This can take several rounds and reboots.
2. **Play Store** → profile icon → *Manage apps & device → Update all*.
3. Uninstall or disable what you don't need, such as Netflix, Microsoft Office, OneDrive, Samsung Free, Game Launcher, Kids and Bixby: *Settings → Apps → [app] → Uninstall* or *Disable*. (The ADB bonus section can do this in one go.)

✅ **Done when:** the tablet is updated, on Wi-Fi, has only the dedicated Google account, and has no screen lock.

---

## Part 4: Prepare the tablet for 24/7 use

These settings keep the tablet running for months without overheating, swelling its battery, or killing your services. Menu names are from One UI 3.1 (Android 11). If one is missing, use the search icon in Settings.

### 4.1 Battery
1. **Protect battery:** *Settings → Battery and device care → Battery → More battery settings → **Protect battery: on***. Charging then stops at 85% and the tablet runs from the charger. This is the most important setting for a device that stays plugged in.
   If your firmware doesn't have it, plug the charger into a **smart plug or a mechanical timer** that gives power for about 2 hours, twice a day (the tablet runs 10+ hours on battery with the dashboard), so the battery isn't held at 100% all the time.
2. **Power saving mode:** off.
3. *Battery → Background usage limits*:
   - **Put unused apps to sleep: off**
   - *Never sleeping apps* → **+** → add the hub apps as you install them (Tailscale, Syncthing-Fork, Termux, Termux:Boot, Termux:API, PPSMonitor, Fully Kiosk).
4. *Battery → More battery settings* → **Adaptive battery: off**.
5. *Battery and device care → ⋮ → Automation*:
   - **Auto optimise daily: off.** It closes background apps.
   - **Auto restart at set times: on**, weekly, e.g. Monday 04:00. The reboot test in Part 12 checks that everything comes back by itself.

### 4.2 Display and sound
1. *Display* → **Dark mode** on. *Screen timeout* doesn't matter: Fully Kiosk keeps the screen on.
2. *Display → Edge panels / Navigation bar*: optional, nothing needed.
3. *Lock screen* → **Always On Display: off** (if your firmware shows it).
4. *Sounds and vibration* → mute everything. *Notifications → Do not disturb* → **on**, schedule *Always*, so the tablet never beeps at night.
5. *Notifications* → turn off notifications for apps you don't care about.

### 4.3 Network and Bluetooth
1. **Fixed MAC address** (needed for the IP reservation in step 2): *Settings → Connections → Wi-Fi* → ⚙ next to your network → *Advanced* → **MAC address type → Phone/Tablet MAC** (the device's own, not *Randomised*). Reconnect.
2. **Reserve an IP address** on your router: in the router's admin page (often `192.168.1.1`), under *DHCP / LAN / Address reservation*, bind the tablet's MAC address to a fixed IP, e.g. `192.168.1.50`. Write it down; this guide calls it `<tablet-ip>`.
3. *Wi-Fi → ⋮ → Advanced*: turn off anything like *Wi-Fi power saving* if present.
4. **Bluetooth: on.** PPSMonitor reads the BLUETTI over Bluetooth. NFC and (LTE model) mobile data: off.
5. **Optional, most stable:** a USB-C hub with Ethernet and USB-PD pass-through lets you charge and use wired Ethernet at the same time.

### 4.4 Developer options
1. *Settings → About tablet → Software information* → tap **Build number** 7 times.
2. *Settings → Developer options*:
   - **Stay awake: on.** The screen stays on while charging.
   - Leave everything else at the default. (Android 11 has no "phantom process" limit, so the *Disable child process restrictions* step that newer phones need doesn't apply.)

### 4.5 Placement
- Take any case or cover off (heat). Mount or stand the tablet **in landscape** within Bluetooth range of the BLUETTI.
- Plug in the charger.

✅ **Done when:** *Protect battery* is on (or a timer plug is in place), the tablet has a reserved IP, Bluetooth is on, and the screen stays on while charging.

---

## Part 5: Tailscale

**Why:** Tailscale gives every device a private address that works from anywhere, with no ports opened on your router. The tablet acts as:
- **subnet router:** from anywhere you can reach your router page, Navidrome, Syncthing and anything else on `192.168.1.x`;
- **exit node:** when you want it (public Wi-Fi, a Ukrainian IP while abroad), all your traffic goes out through home. It's fine for browsing and banking. Android exit nodes are slow, so don't expect 4K streaming.

### 5.1 Account and app on the tablet
1. On your PC, go to **https://tailscale.com** → *Get started* → sign in with Google, Microsoft or GitHub. The free Personal plan is enough.
2. On the tablet: Play Store → **Tailscale** → install → open → *Get started* → sign in with the **same** account → allow the VPN connection.

### 5.2 Exit node and subnet route (on the tablet)
1. In the Tailscale app: **Exit node → Run as exit node** → confirm.
2. Tap your **avatar → Settings → Subnet routing → Add route** → enter your home network, e.g. `192.168.1.0/24` (use your router's range). The tablet is also an exit node, so set the toggle shown there to **on**.
3. **Always-on VPN:** Android *Settings → Connections → More connection settings → VPN* → ⚙ next to Tailscale → **Always-on VPN: on**.
4. *Settings → Apps → Tailscale → Battery* → **Unrestricted**. Also *Settings → Battery → Background usage limits → Never sleeping apps → +* → Tailscale.

### 5.3 Admin console (on the PC, https://login.tailscale.com/admin/machines)
1. Find the tablet → **⋯ → Edit machine name** → `home-tab`.
2. **⋯ → Edit route settings** → tick **Use as exit node** and tick the **subnet** (`192.168.1.0/24`) → *Save*.
3. **⋯ → Disable key expiry.** Otherwise the tablet logs out after about 6 months, and you'll be away when it happens.
4. **DNS** tab (top menu) → check **MagicDNS** is enabled. Names like `home-tab` then work.

### 5.4 Your other devices
1. Install Tailscale on your PC, laptop and phones, signed in with the same account.
2. **Reach home:** just open `http://192.168.1.1` or `http://home-tab:4533`. The subnet route handles it; no exit node needed.
3. **Browse through home:** Tailscale menu → *Exit node → home-tab*. Check at https://whatismyipaddress.com: it should show your home IP. Switch it off afterwards for full speed.

✅ **Done when:** the admin console shows `home-tab` online with the *Exit Node* and *Subnets* badges.

---

## Part 6: Syncthing

**Why:** Syncthing copies folders directly between your devices, with no cloud. The tablet receives four kinds of folder. The small Hub folder stays in internal storage; the big ones go on the microSD card (`XXXX-XXXX` stands for the card's id, see 6.0):

| Folder | From (PC / phones) | To (tablet) | Tablet folder type | Versioning |
|---|---|---|---|---|
| **Hub**: dashboard code and setup script | `C:\Users\Oleksandr\source\repos\tab-hub` | `/storage/emulated/0/Hub` (internal) | Receive Only | Off |
| **Music** for Navidrome | your PC music folder | `/storage/XXXX-XXXX/Music` (card) | Receive Only | Off |
| **Backup** of PC documents | e.g. `C:\Users\Oleksandr\Documents` | `/storage/XXXX-XXXX/Backups/PC-Documents` (card) | Receive Only | **Staggered, 365 days** |
| **Backup** of phone photos | each phone's `DCIM/Camera` | `/storage/XXXX-XXXX/Backups/<Name>-Photos` (card) | Receive Only | **Staggered, 365 days** |

**Receive Only + versioning = a real backup:** changes flow only *to* the tablet, and deleted or overwritten files are kept in a `.stversions` folder (inside each folder, so on the card too).

### 6.0 Storage plan: the microSD card
Internal storage holds Android, the apps, Termux, Navidrome's database and the Hub folder. Keep **at least 3 GB free** there; the bot warns below 1 GB. Everything big goes on the card.

1. **Choose a high-endurance card**, e.g. Samsung PRO Endurance or SanDisk High/Max Endurance. Syncthing and a year of file versions write to it all the time, and ordinary cards wear out and fail without warning.
2. **Put it in and format it as portable storage:** open the tray with the SIM tool, insert the card, then *Settings → Battery and device care → Storage → ⋮ → Advanced → SD card → Format*. Samsung formats cards of 64 GB and up as exFAT, which is what you want.
3. **Find the card's id**, the `XXXX-XXXX` in its path (e.g. `1A2B-3C4D`): Syncthing-Fork's folder browser shows it as the SD card, `adb shell ls /storage` shows it from the PC (see the Bonus section), and after Part 7 `hubctl health` shows it under *storage* (Termux isn't allowed to list `/storage` itself).
4. **Plan the space.** A 64 GB card has about 58 GB usable. Add up your `Documents` folder and each phone's camera folder, add about a third for old versions, and keep 3–5 GB free. Music gets what is left: roughly 150 FLAC albums or 500 MP3 albums need 50 GB. If it doesn't fit, give versioning a shorter *Maximum Age* (e.g. 90 days) or leave the music out.
5. **Never put these folders under `/storage/XXXX-XXXX/Android/data/...`**, even if an app suggests it: Android deletes that folder when the app is uninstalled, backups included. Use paths at the card's root, as in the table.

Syncthing-Fork can write anywhere on the card because it has **All files access** (6.1). Termux only reads the card (Navidrome needs nothing more).

### 6.1 Install on the tablet
1. In Chrome on the tablet, open **https://f-droid.org** → *Download F-Droid* → open the downloaded file. When Android asks, allow *Install unknown apps* for Chrome → *Install*.
2. Open **F-Droid** and wait for "Updating repositories". Search **Syncthing-Fork** → *Install* (allow F-Droid to install apps).
   - The official Syncthing Android app was discontinued in 2024. Syncthing-Fork is the maintained community version, and the F-Droid build is the recommended source.
3. Open Syncthing-Fork. Grant **All files access** (this also lets it write to the microSD card), **Notifications** and **Ignore battery optimisation**.
4. Menu (☰) → **Settings**:
   - *Behaviour / Run conditions*: run **always**, not only on charging or Wi-Fi.
   - **Start on boot: on.**
   - *Syncthing options* → **GUI listen address** `0.0.0.0:8384`. Set a **GUI username and password**.
5. Add Syncthing-Fork to **Never sleeping apps** and set its battery use to **Unrestricted** (as for Tailscale).

### 6.2 Install on the PC
1. Open a terminal: `winget install Syncthing.Syncthing`
   (or install *Syncthing Windows Setup* from https://github.com/Bill-Stewart/SyncthingWindowsSetup, which runs it in the background at login).
2. Start it and open **http://127.0.0.1:8384**. Set a GUI password when asked.

### 6.3 Pair the PC and the tablet
1. PC web UI → **Actions → Show ID** (a QR code).
2. Tablet → **Devices → +** → scan the QR code → name it `PC` → save.
3. The PC shows "New device home-tab wants to connect" → **Add device**.
4. **Sync over Tailscale too** (works even when you're away): on the PC, edit device *home-tab* → *Advanced* → **Addresses** = `tcp://home-tab:22000, dynamic`. On the tablet, edit *PC* → Addresses = `tcp://<pc-tailscale-name>:22000, dynamic`.

### 6.4 Folder 1: Hub (dashboard code)
1. **PC:** before sharing, create the dashboard config on the PC so you can edit it comfortably there:
   copy `C:\Users\Oleksandr\source\repos\tab-hub\dashboard\config.example.json` to `config.json` in the same folder. You'll fill it in during Part 8; defaults are fine for now.
2. PC web UI → **Add Folder**:
   - *General*: Label `Hub`, Folder path `C:\Users\Oleksandr\source\repos\tab-hub`
   - *Sharing*: tick `home-tab`
   - *Advanced*: **Folder Type: Send Only**
   - *Ignore Patterns*: `.git` and `__pycache__` (one per line). The Git history stays on the PC; `config.json` files are **not** ignored here, because the tablet needs them.
   - Save.
3. **Tablet:** accept the notification "PC wants to share folder Hub":
   - Folder path: `/storage/emulated/0/Hub`
   - **Folder type: Receive Only**
   - Save.
4. A minute later `/storage/emulated/0/Hub/dashboard/server.py` exists on the tablet. From now on, **every change you save on the PC reaches the tablet automatically.** The dashboard reloads itself when `index.html` or `config.json` changes.

### 6.5 Folder 2: Music
Same steps. PC folder: your music library (e.g. `D:\Music`), **Send Only**. Tablet path: **`/storage/XXXX-XXXX/Music`** on the card, **Receive Only**, no versioning.
Navidrome uses this folder automatically: the setup script in Part 7 finds the card and sets `MusicFolder` to `/storage/XXXX-XXXX/Music`. Without a card it falls back to `/storage/emulated/0/Music`.

**On every card folder** (Music and the backups below), set *Advanced* → **Minimum Free Disk Space** to `3` GB (`%` → `GB`). Syncthing then pauses that folder instead of filling the card, and the bot reports the full card.

### 6.6 Folder 3: PC backup (optional but recommended)
1. **PC:** Add Folder → Label `PC-Documents`, path `C:\Users\Oleksandr\Documents` → share with `home-tab` → *Advanced*: **Send Only**.
   Back up only what matters (e.g. `Documents\Important`) if the card is small. If `Documents` is in **OneDrive**, make that folder *Always keep on this device* first (right-click it in Explorer): Syncthing can't read OneDrive's online-only files and reports "Access to the cloud file is denied".
   *Ignore Patterns* tab:
   ```
   (?d)desktop.ini
   (?d)Thumbs.db
   node_modules
   *.tmp
   ```
2. **Tablet:** accept → path `/storage/XXXX-XXXX/Backups/PC-Documents` (card) → **Receive Only** → *File Versioning*: **Staggered**, Maximum Age **365** days.

### 6.7 Folder 4: family phone photos (optional)
On each family phone: install Syncthing-Fork → pair it with `home-tab` (scan the tablet's QR code from *☰ → Show device ID*) → *Folders → +* → choose `DCIM/Camera` → **Send Only** → share with `home-tab`.
On the tablet: accept → `/storage/XXXX-XXXX/Backups/<Name>-Photos` (card) → **Receive Only** → **Staggered** versioning.
If those phones also run Tailscale, photos back up from anywhere, not only at home.
**Second copy on the PC:** on the phone, share the same folder with the PC too, and accept it on the PC as **Receive Only** with versioning, e.g. `D:\Backups\<Name>-Photos`. The always-on tablet passes the photos on, so the PC doesn't have to be on when the phone syncs. For a permanent archive, also set the PC folder's advanced option **Ignore Delete**, so photos deleted on the phone stay on the PC.
**Don't** use one shared Send & Receive "Backups" folder for everything: a deletion or a broken file on any device would spread to every copy.

> **This is one copy in one place, on a memory card.** For irreplaceable files, also copy the card's `Backups` folder to an external drive every month or so (the 3-2-1 rule). SD cards can die all at once. Every few months, test a restore: open a file from the tablet's backup folder or its `.stversions` folder.

✅ **Done when:** the Hub folder shows "Up to Date" on both sides and `/storage/emulated/0/Hub/termux/setup.sh` exists on the tablet.

---

## Part 7: Termux and background services

**Why:** Termux is a Linux command-line environment for Android, with no root needed. It runs the dashboard server, Navidrome and SSH. **termux-services** restarts them if they crash, and **Termux:Boot** starts them after a reboot.

### 7.1 Install the apps (from F-Droid, all from the same source)
1. F-Droid → install **Termux**, **Termux:Boot** and **Termux:API**. The Telegram bot uses Termux:API to read the tablet's battery temperature.
   Don't mix in the Google Play version of Termux: the apps must come from the same source to work together.
2. **Open Termux:Boot once** and close it. This registers it to run at boot.
3. For **Termux**, **Termux:Boot** and **Termux:API**: *Settings → Apps → [app] → Battery → Unrestricted*, and add them to **Never sleeping apps**.
4. *Settings → Apps → Termux* → turn off **Pause app activity if unused** (or *Remove permissions if app is unused*).

### 7.2 Run the setup script
1. Open **Termux** and run:
   ```bash
   termux-setup-storage
   ```
   Tap **Allow**. This links `~/storage/shared` to the tablet's storage.
2. Run the setup script (it arrived through the Hub folder):
   ```bash
   bash ~/storage/shared/Hub/termux/setup.sh
   ```
   It installs `python`, `navidrome` (with `ffmpeg`), `termux-services`, `openssh` and `termux-api`, writes the service and boot scripts, and installs the `hubctl` maintenance command. This takes 3–10 minutes. Answer `Y` if anything asks.
   It prints **Navidrome music folder:** with the path it chose: `/storage/XXXX-XXXX/Music` when the card is in. To pick another folder, run it as `HUB_MUSIC=/path/to/Music bash ~/storage/shared/Hub/termux/setup.sh` the first time. Later runs keep the folder already in `~/.config/navidrome/navidrome.toml`.
3. When it says **NEXT**: type `exit`, swipe Termux away from Recent apps, open Termux again.
4. Run the script **a second time**:
   ```bash
   bash ~/storage/shared/Hub/termux/setup.sh
   ```
   This time it enables and starts the services and prints their addresses.
5. Set a password for SSH (used in the bonus section and for maintenance):
   ```bash
   passwd
   ```

### 7.3 Check
```bash
sv status dashboard navidrome sshd      # all three should say "run:"
curl -s localhost:8080/healthz          # prints: ok
```
The Termux notification should say **"wake lock held"**. If it doesn't, pull down the notification and tap *Acquire wakelock*.

**Useful commands:**

| Command | What it does |
|---|---|
| `hubctl health` | full check: services, endpoints, battery, internal storage and the card, the music folder, pending updates, recent errors |
| `hubctl status` / `hubctl logs dashboard 100` / `hubctl restart all` | short versions of the commands below |
| `sv restart dashboard` | restart a service (`navidrome`, `hub-bot`, `sshd` likewise) |
| `sv down navidrome` / `sv up navidrome` | stop or start until the next boot |
| `sv-disable navidrome` / `sv-enable navidrome` | permanently off or on |
| `tail -f $PREFIX/var/log/sv/dashboard/current` | live log (Ctrl+C to quit) |

✅ **Done when:** `sv status` shows all three running.

---

## Part 8: Dashboard

**What it shows** (laid out for the Tab S5e's 16:10 screen in landscape):

| Left half | Right half |
|---|---|
| Large clock, the date, the current air-raid status for your oblast, and the **tablet's own battery** (charge, charging, temperature when hot) | Current weather: feels-like, humidity, wind and gusts, pressure, sunrise and sunset |
| **Power block:** BLUETTI charge ring, runtime or time to full, watts in and out, grid status, the next outage or restoration with a countdown | The next 24 hours in 2-hour steps, with rain probability |
| Outage schedule bars for **today and tomorrow** | 7-day forecast (weekends highlighted) |
| **24-hour chart:** charge line, outages shaded red, load in grey | Calendar events for the next 7 days, from as many calendars as you like |
| **NBU USD and EUR** rates with change, tomorrow's rate once published, and 30-day trend lines | |

A red **air-raid banner** appears across the top during an alert (see 8.7).

**Notifications and taps:** while the tablet has notifications, a block beside the calendar lists them (app, time, title and the start of the text), newest first, and each one disappears once it is opened, swiped away or read elsewhere. Always-on notifications (Termux, Syncthing, Tailscale, Fully, PPSMonitor, Android) are never shown; hide more apps with `notifications.ignore` (package names) in `config.json`. Tap a notification to open its app, the clock for Clock, the weather for Weather and the calendar for Calendar (`apps` in `config.json`). This needs **Notification access** for Termux:API (*Settings → Apps → ⋮ → Special access → Notification access*). Use the Recent apps button to come back to the dashboard.

**Night mode:** from `night.start` to `night.end` only a dimmed clock is shown (`"night": null` turns this off). Tap the screen to see the full dashboard for a minute; each further tap restarts the minute, and the first tap never opens an app.

**Burn-in care:** every other hour the layout mirrors itself (columns swap sides, text flips alignment), and every minute the whole screen drifts a few pixels, so static labels and card edges don't sit on the same pixels all day. Open `http://localhost:8080/?flip=1` or `?flip=0` to look at one layout.

**How it works:** `dashboard/server.py` (Python standard library only) fetches weather from **Open-Meteo** (free, no key), rates from the **NBU's official API**, your calendars' **iCal (.ics) links**, the station from the **PPSMonitor app** running on the same tablet, the outage schedule from **Prykarpattiaoblenergo**, and air-raid alerts; the tablet's battery comes from its kernel files. It caches each source and keeps showing the last good data if the internet drops; errors appear as a small red line at the bottom right (a missing station shows in the power card instead). `index.html` draws the screen and refreshes every 30 seconds.

### 8.1 Edit the config (on the PC)
Open `C:\Users\Oleksandr\source\repos\tab-hub\dashboard\config.json` in VS Code. Every save syncs to the tablet, and the server reloads the config by itself.

```json
{
  "bind": "127.0.0.1",
  "port": 8080,
  "timezone": "Europe/Kyiv",
  "lang": "uk",
  "location": { "name": "Kyiv", "lat": 50.45, "lon": 30.52 },
  "currencies": ["USD", "EUR"],
  "rate_history_days": 30,
  "calendars": [
    { "name": "Family", "url": "https://calendar.google.com/calendar/ical/.../basic.ics", "color": "#4f9cf9" },
    { "name": "Holidays", "url": "https://calendar.google.com/calendar/ical/uk.ukrainian%23holiday%40group.v.calendar.google.com/public/basic.ics", "color": "#f5a524" }
  ],
  "days_ahead": 7,
  "max_events": 20,
  "weather": { "hourly_hours": 24, "hourly_step": 2, "days": 7 },
  "night": { "start": "23:00", "end": "07:00", "brightness": 0.25 },
  "refresh_minutes": { "weather": 15, "rates": 30, "calendar": 10 }
}
```

| Setting | Meaning |
|---|---|
| `lang` | `"en"` or `"uk"`: labels, weekday and month names |
| `location` | Your coordinates. Find them by right-clicking your home in Google Maps (the first menu line is `lat, lon`), or with `https://geocoding-api.open-meteo.com/v1/search?name=Lviv` |
| `currencies` | `["USD", "EUR"]`, up to three side by side (e.g. add `"PLN"`) |
| `weather` | Hourly forecast length and step (24 h every 2 h fills the row), and the number of forecast days (7) |
| `calendars` | Any number of iCal links (see 8.2). `color` is the dot shown beside each event. |
| `night` | Between these times only a dimmed clock is shown (`brightness` 0–1) |
| `bind` | Keep `127.0.0.1`: the dashboard is only reachable on the tablet itself. Use `0.0.0.0` only if you want to open it from other devices too; your calendar contents would then be visible on your network. |

### 8.2 Getting your calendar links
**Google Calendar** (on the PC, at https://calendar.google.com):
1. ⚙ → **Settings** → in the left column under *Settings for my calendars*, click the calendar.
2. Scroll to **Integrate calendar** → copy **Secret address in iCal format**.
3. Paste it as `"url"`. Repeat for each calendar, family members' shared calendars included.

> The secret address works like a password: anyone with it can read that calendar. If it leaks, the same page has a *Reset* button. Google refreshes these feeds with a delay, so a new event can take a while to appear on the dashboard (from minutes up to a few hours).

**Ukrainian public holidays:** the example above already contains Google's public "Holidays in Ukraine" calendar.

**Outlook.com / Microsoft 365:** Outlook on the web → ⚙ → *Calendar → Shared calendars → Publish a calendar* → choose the calendar, **Can view all details** → *Publish* → copy the **ICS** link. On work accounts, your administrator may have disabled publishing.

**Apple iCloud:** Calendar app → share a calendar → **Public Calendar** → copy the link (`webcal://` works as is).

### 8.3 Preview on the PC (optional)
```powershell
cd C:\Users\Oleksandr\source\repos\tab-hub\dashboard
pip install tzdata
python server.py
```
Open http://localhost:8080 and press F12 → device toolbar → **1280 × 800** to see what the tablet shows in landscape (800 × 1280 for portrait). Ctrl+C stops it. To print the data without a browser: `python server.py --dump`.

### 8.4 Show it full-screen on the tablet: Fully Kiosk Browser
1. Play Store → **Fully Kiosk Browser & App Lockdown** → install → open.
2. Start URL: `http://localhost:8080`.
3. Open settings: swipe in from the left edge → **Settings**:

| Section | Setting |
|---|---|
| Web Content Settings | Start URL `http://localhost:8080` |
| Toolbars & Appearance | *Show Status Bar* **off** · *Show Navigation Bar* **off** · *Show Action Bar* **off** (true full screen) |
| Device Management | *Keep Screen On* **on** · *Screen Brightness* ~ **80–100** (of 255) · *Screen Orientation* **Landscape** · *Launch on Boot* **on** · *Unlock Screen* **on** |
| Web Auto Reload | *Auto Reload on Page Error* **on** · *Auto Reload on Network Reconnect* **on** (names vary slightly by version) |
| Advanced Web Settings | *Enable Zoom* **off** |

4. Set Fully's battery use to **Unrestricted** and add it to **Never sleeping apps**.
5. **Optional PLUS licence** (about €8, one-time, per device): *Device Management → Schedule wakeup/sleep* turns the screen **fully off** at night, and *Motion detection* wakes the screen only when someone walks by. Both are the best protection against OLED burn-in.

### 8.5 Caring for the OLED screen
The Tab S5e has a Super AMOLED screen. A static picture shown for months can leave a faint permanent image. The dashboard already helps:
- a pure black background, so those pixels are off;
- the whole layout drifts a few pixels every minute;
- a night mode that shows only a dimmed clock.

You can help further: keep brightness at or below 50%, and use the PLUS sleep schedule if you can. Expect some wear over a year or two. For a retired tablet, that's an acceptable trade.

### 8.6 Changing the look
- Everything visible is in `dashboard/index.html`: colours at the top (`:root`), sizes in `rem`, where 1 rem = 1% of the screen height (so the layout scales to any screen). Portrait mode only shrinks that unit and stacks the halves. Save on the PC, and the tablet reloads the page within a minute.
- To add more data sources (Monobank rates, fuel prices…), ask Claude Code to extend `server.py` and `index.html`.

### 8.7 Power station, outage schedule and air-raid alerts
Add these two blocks to `dashboard/config.json` (they are in `config.example.json` too):

```json
"power": {
  "status_url": "http://127.0.0.1:8765/status",
  "queue": "4.2"
},
"air_raid": {
  "enabled": true,
  "provider": "ubilling",
  "region": "Івано-Франківська область",
  "label": "Івано-Франківська обл."
}
```

| Setting | Meaning |
|---|---|
| `power.status_url` | Where the station's readings come from. `http://127.0.0.1:8765/status` is the PPSMonitor app on this tablet (set it up below). With an ESP32 instead, use its address, e.g. `http://<esp32-ip>/status`. Leave it empty to hide the station; the schedule still works. |
| `power.queue` | Your outage queue (find it by address on https://svitlo.oe.if.ua), e.g. `4.2`. Empty hides the schedule. |
| `air_raid.region` | The oblast name exactly as the alert service writes it: `"Івано-Франківська область"`, `"Київська область"`, `"м. Київ"`, … A wrong name shows an error listing the valid ones. |
| `air_raid.provider` | `"ubilling"` (free, no key, an aggregator of official alerts), or `"alerts.in.ua"` with `"token"` (request one from api@alerts.in.ua) and `"uid"` (the oblast id from their docs). |

**Station data from the PPSMonitor app (no ESP32).** The station allows only one Bluetooth connection, so the tablet becomes the device that holds it, and shares the readings:
1. Build the app on the PC: `cd C:\Users\Oleksandr\source\repos\PPSMonitor\android; .\build.ps1`. Install it with the tablet on USB: `& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" install -r "$env:LOCALAPPDATA\PPSMonitor\android\PPSMonitor.apk"`.
2. On your personal phone, close the PPSMonitor and BLUETTI apps (or turn its Bluetooth off), so the station is free.
3. On the tablet, open PPSMonitor → **Налаштування**: **Джерело даних** = *Лише Bluetooth*; **Знайти станцію** and tap your station; turn on **Стежити у фоні та сповіщати**; **Оновлення даних у фоні** = *Постійно*; turn on **Ділитися даними станції з іншими пристроями**; tap **Не обмежувати роботу у фоні**; **Зберегти**. Add PPSMonitor to *Never sleeping apps* (4.1). Keep the tablet within ~10 m of the station.
4. Check it in Termux: `curl -s http://127.0.0.1:8765/status`. You should see JSON with `"battery"` and `"source":"ble"`.
5. Optional: on your personal phone set PPSMonitor's **Адреса ESP32** to `home-tab:8765` (over Tailscale, also away from home) and **Джерело даних** = *Лише ESP32*. It then shows the same readings without taking the Bluetooth link. The Samsung TV app can use the tablet's LAN IP the same way.

**What you see:**
- **Grid status** comes from the station when it can measure grid voltage. Otherwise the planned state from the schedule is shown, marked *за графіком* (by schedule).
- **Next event:** *Відключення о 18:00–22:00 · через 2 год* (outage at…) or *Увімкнення о 02:00 · через 40 хв* (power back at…). A **?** means the end time depends on tomorrow's schedule, which isn't published yet.
- **Schedule bars:** today's and tomorrow's planned outages in red, with a white marker for the current time. Tomorrow shows a striped bar until the schedule is published.
- **24-hour chart:** the station's charge (blue line), periods without grid power (red), and the peak load in each 5 minutes (grey). The dashboard server records it itself, every minute, and keeps it across restarts in `~/.local/state/home-hub-dashboard.json`, so it fills up during the first day.
- **Air-raid status** under the date: green *Тривоги немає* (no alert) with the time of the last all-clear within 24 hours, or red *Повітряна тривога* with the start time and duration. The red banner across the top appears as well during an alert.
- **Air-raid banner:** red across the top with the start time and duration. It overrides night mode, so it is visible at 3 a.m. too. After the all-clear it turns green for 15 minutes, then disappears.

✅ **Done when:** the dashboard fills the screen in landscape with weather, rates, the power block with its chart and your events, and the bottom right says "updated HH:MM".

---

## Part 9: Navidrome music server

**Why:** your music, streamed to any phone, PC or car from your own server, with playlists, favourites, offline downloads in apps, and family accounts. Over Tailscale it works anywhere, with nothing exposed to the internet.

### 9.1 Create the admin account (do it straight away)
1. On the PC, open **http://home-tab:4533** (or `http://<tablet-ip>:4533`).
2. The first visitor creates the **admin** account. Choose a username and a strong password.

### 9.2 Add music
- Put music in the PC folder you synced in 6.5. Syncthing copies it to `/storage/XXXX-XXXX/Music` on the card, and Navidrome picks it up within 30 minutes.
- To scan now: web UI → activity icon (top right) → **Quick scan** (or *Full scan* after big changes).
- **Tags decide how it looks.** Navidrome groups by tags, not folders. Fix messy tags and cover art on the PC with **MusicBrainz Picard** (free) before syncing, and put a `cover.jpg` in each album folder.
- Supported formats: MP3, FLAC, M4A/AAC, OGG, Opus, WAV and more.

### 9.3 Users
Web UI → avatar → **Users → +**: one account per family member. Each gets their own playlists and favourites.

### 9.4 Apps (any Subsonic-compatible app works)
| Platform | App | Notes |
|---|---|---|
| Android | **Symfonium** (paid, about €5) | The best option: offline cache, Android Auto, Chromecast |
| Android | **Tempus** (free, GitHub / F-Droid) | Good free option |
| Android | **Ultrasonic** (free, F-Droid) | Simple and reliable |
| iPhone | **Amperfy** (free), **play:Sub**, **Narjo** | |
| Windows / macOS / Linux | **Feishin** (free) | Desktop player |
| Any browser | Navidrome web UI | Built in |

In the app, add a server:
- **URL:** `http://home-tab:4533`. This works at home and away, as long as Tailscale is on in that device.
- **Username / password:** your Navidrome account.

### 9.5 Saving mobile data (transcoding)
Web UI → avatar → **Players**. Each app that has connected appears here. Set **Max bit rate** (e.g. 128) and **Transcoding** (e.g. *opus*) for the phone apps you use on mobile data. `ffmpeg` is already installed for this.

### 9.6 Optional extras
- **Scrobbling** to Last.fm or ListenBrainz: see the Navidrome docs → *Configuration options* → `LastFM.*` / `ListenBrainz.*`. Edit `~/.config/navidrome/navidrome.toml` in Termux, then run `sv restart navidrome`.
- Settings reference: https://www.navidrome.org/docs/usage/configuration-options/

✅ **Done when:** you can play a song in an app on your phone with Wi-Fi off and Tailscale on.

---

## Part 10: Telegram bot

**Why:** you check on the house from anywhere and get told when something needs you, without opening dashboards.

| Command | Reply |
|---|---|
| `/status` | Tablet uptime, battery temperature and charge, internal storage and the microSD card, Dashboard and Navidrome up or down, and every Syncthing folder with when its source device was last seen |
| `/rate` | NBU USD/UAH, the change, and tomorrow's rate once published |
| `/power` | Station charge and runtime, grid on or off, next outage or restoration, and today's and tomorrow's schedule |
| `/alert` | Air-raid alert state for your oblast |

**Automatic messages:**

| Alert | When | Clears with a message when |
|---|---|---|
| 🌡 Tablet overheating | battery temperature ≥ 42 °C | it drops below 38 °C |
| 💾 Storage or microSD card almost full | ≥ 90% used or less than 1 GB free, for each of the two | it drops back |
| 💾 microSD card not found | the card was seen before and is now missing (unmounted, loose or dead) | it is back |
| ❌ Service down | Dashboard or Navidrome fails 2 checks in a row (5 min apart) | it responds again |
| 🗄 Backup stale | a Syncthing folder's source device hasn't connected for 48 h (configurable per folder) | it syncs again |
| ⚠️ Syncthing folder error | a folder is in an error state | the error clears |
| ⚡ / 🔌 Grid restored / lost | the station's grid reading changes, confirmed by two readings 30 s apart | — |
| 🔋 Station charge | it falls to a level you choose, e.g. 30% and 15% | — |
| 🚨 Air-raid alert | an alert starts in your oblast | ✅ the all-clear |

The bot gets rate, power and alert data from the dashboard server, so it needs nothing extra for those.

### 10.1 Create the bot (on your phone or PC, in Telegram)
1. Open a chat with **@BotFather** → `/newbot` → give it a name (e.g. *Дім*) and a username ending in `bot` (e.g. `my_home_hub_bot`).
2. BotFather replies with a **token** like `123456789:AA...`. Treat it like a password.

### 10.2 Get a Syncthing API key (lets the bot read folder states)
On the PC, open the tablet's Syncthing GUI (`https://home-tab:8384`; accept the certificate warning), or on the tablet use Syncthing-Fork → ☰ → *Web GUI*. Go to **Actions → Settings → General → API Key** and copy it.

### 10.3 Configure (on the PC)
1. Copy `C:\Users\Oleksandr\source\repos\tab-hub\bot\config.example.json` to `config.json` in the same folder.
2. Fill in:
   - `token`: from BotFather.
   - `syncthing.api_key`: from 10.2.
   - `allowed_chat_ids`: leave `[]` for now.
   - `syncthing.stale_hours_per_folder`: the default `stale_hours` is 48. Give folders whose source isn't on every day a longer limit, using the folder **ID** shown in Syncthing (e.g. `"hub": 720` = 30 days).
   - `notify.station_battery_levels`: e.g. `[30, 15]`; `[]` turns these alerts off.
   - `card_path`: `"auto"` finds the microSD card by itself; `""` if the tablet has no card. `checks.disk_alert_percent` and `checks.disk_alert_free_gb` set when storage counts as almost full.
3. Save. Syncthing delivers it to the tablet.

### 10.4 Start it (in Termux on the tablet, or over SSH)
1. Re-run the setup script. Now that `bot/config.json` exists, it creates and starts the `hub-bot` service:
   ```bash
   bash ~/storage/shared/Hub/termux/setup.sh
   ```
2. In Telegram, open your bot and send `/start`. It replies **"Not authorised. Your chat id: 123456789"**.
3. Put that number in `allowed_chat_ids` on the PC, e.g. `[123456789]`, and save. Add family members' ids too if you want them to get alerts.
4. Restart the bot (`hubctl restart hub-bot`) and send `/status`.

**Test without sending anything:** `hubctl bot-test` prints every reply and the alerts it *would* send right now.

✅ **Done when:** `/status`, `/rate`, `/power` and `/alert` answer in Telegram.

---

## Part 11: Claude Code as the tablet's maintainer

**Why:** Claude Code on your PC can log into the tablet over SSH (through Tailscale), check its health, read logs, apply updates and fix the dashboard or bot code. It works from this folder, which already contains:
- `CLAUDE.md`: what runs where, how to test, and the rules (it asks before updating or restarting anything, and never touches your backups);
- `/hub-checkup`: a slash command for a full health check;
- `.claude/settings.json`: lets the read-only checks run without permission prompts.

### 11.1 Key-based SSH from the PC (one time, in PowerShell)
```powershell
# 1. a key, if you don't have one yet (press Enter at the prompts)
if (-not (Test-Path $env:USERPROFILE\.ssh\id_ed25519)) { ssh-keygen -t ed25519 -f $env:USERPROFILE\.ssh\id_ed25519 }

# 2. a short name for the tablet (Termux ignores the user name; any works)
Add-Content $env:USERPROFILE\.ssh\config "`nHost home-tab`n  HostName home-tab`n  Port 8022`n  User hub`n  IdentityFile ~/.ssh/id_ed25519`n  ServerAliveInterval 30"

# 3. copy the key to the tablet (asks once for the Termux password from Part 7.2)
Get-Content $env:USERPROFILE\.ssh\id_ed25519.pub | ssh home-tab "cat >> ~/.ssh/authorized_keys"

# 4. test: no password prompt any more
ssh home-tab hubctl status
```
`HostName home-tab` works through Tailscale MagicDNS, at home and away. Without Tailscale on the PC, use the tablet's LAN IP instead.

### 11.2 Use it
Open this folder in VS Code (or `cd C:\Users\Oleksandr\source\repos\tab-hub` and run `claude`), then:

| You type | What happens |
|---|---|
| `/hub-checkup` | Runs `hubctl health` and reports services, temperature, storage, pending updates and log errors, with proposed fixes |
| `/hub-checkup update` | The same, and installs pending Termux updates |
| "Navidrome is slow, find out why" | Reads logs and process lists over SSH and explains |
| "Show EUR as well" / "add the fuel price to the dashboard" | Edits `config.json` or the code here, tests it on the PC, and Syncthing deploys it |

Everything Claude Code runs on the tablet goes through `ssh home-tab …`, so you see each command, and changes ask for your approval first.

✅ **Done when:** `/hub-checkup` returns a report.

---

## Part 12: Final tests

1. **Reboot test:** hold the power button → *Restart*. Don't touch the tablet. Within about 2 minutes:
   - [ ] the dashboard is back on screen (Fully launched itself)
   - [ ] `http://home-tab:4533` opens from your PC
   - [ ] `http://home-tab:8384` (Syncthing) opens from your PC
   - [ ] the Tailscale admin console shows `home-tab` online
   - [ ] the Telegram bot answers `/status`
   - [ ] the power block shows the station's charge again (PPSMonitor reconnected over Bluetooth)
2. **Away test:** on your phone, switch Wi-Fi off and Tailscale on. Then:
   - [ ] open `http://192.168.1.1` (the router)
   - [ ] play music in your Navidrome app
   - [ ] select exit node `home-tab` and check that whatismyipaddress shows your home IP
3. **Restore test:** delete a test file in `Documents` on the PC → on the tablet, open `Backups/PC-Documents/.stversions` → the file is there.
4. **Power-cut test (optional):** unplug the tablet's charger for an hour. Everything keeps running on battery. Plug it back in.

---

## Part 13: Maintenance and troubleshooting

### Routine
| When | What |
|---|---|
| Automatically | The Telegram bot tells you about heat, full storage, stale backups and services that are down |
| Weekly (2 min) | Glance at the dashboard's bottom-right status, or run `/hub-checkup` in Claude Code |
| Monthly | **Update Termux packages.** They don't update by themselves. Run `/hub-checkup update` in Claude Code, or `ssh home-tab hubctl update` |
| Monthly | Check free space on the card (`/status` in the bot) and copy the card's `Backups` folder to an external drive. |
| Monthly | Install Android and Play Store updates. Feel the tablet: warm is fine, hot isn't. **Look for a bulging back or a lifting screen**: that means the battery is swelling, and the tablet must be retired. |
| Every few months | Test a restore from the backups (Part 12, step 3) |

The Tab S5e no longer receives Samsung security updates. Keep it behind Tailscale only, never forward router ports to it, and don't sign in to personal accounts on it. Keep the apps (Tailscale, Syncthing-Fork, Termux packages, Fully) updated: they still get updates on Android 11.

### Problems and fixes
| Symptom | Likely cause → fix |
|---|---|
| Dashboard shows "⚠ server unreachable" | Termux was killed. Open Termux and run `sv status dashboard`. Check: battery **Unrestricted**, **Never sleeping**, *Disable child process restrictions* on, wake lock held. |
| Red error mentioning weather, NBU or a calendar | Internet or that service is down. The last good data stays on screen, so usually just wait. For a calendar error, open its URL in a browser to check it still works. |
| Nothing starts after a reboot | Was Termux:Boot opened once? Is the screen lock "None"? (Apps can't start before the first unlock if a PIN is set.) Is *Launch on boot* enabled in Fully? PPSMonitor restarts its background monitoring by itself after a reboot. |
| Power chart empty or with gaps | It fills from the moment the dashboard server runs. Gaps mean no station data then (PPSMonitor stopped or out of Bluetooth range). |
| Navidrome shows no music | `hubctl health` shows the music folder under *storage*. If it says NOT READABLE, check the card is in (the *card* line of `hubctl health`) or run `termux-setup-storage` again. Then run a full scan in the web UI. |
| Bot says the microSD card is not found, or Syncthing folders on the card show errors | The card came loose or failed. Power the tablet off, reseat the card, start it again. If Android says the card is damaged, replace it; the PC and phones still hold the originals and Syncthing copies them again. |
| Syncthing pauses a folder with "insufficient space" | The card is nearly full. Delete old versions in that folder's `.stversions`, shorten *Maximum Age*, or move music off the card. |
| Syncthing says "Local additions" or "locally changed" on a Receive Only folder | Something was changed on the tablet side. Click **Revert Local Changes**. |
| Tablet gets hot | Lower brightness, take the case off, move it out of the sun, and check `top` in Termux for a runaway process. A Navidrome full scan of a large library is temporarily heavy. |
| Events missing or late | Google's iCal feeds refresh with a delay. Check `days_ahead` / `max_events` in the config. |
| Wrong times on events | Check `timezone` in the config. Outlook feeds use Windows time-zone names; common ones are handled. Note the name shown in the `.ics` file if one isn't. |
| Power block says "Станція: немає даних" (no station data) | Open `power.status_url` in a browser on your network. On the tablet: `curl -s http://127.0.0.1:8765/status`. No answer: PPSMonitor's background monitoring or **Ділитися даними…** is off, or Android stopped the app (set its battery use to *Unrestricted*). `battery` is `null`: the app lost Bluetooth to the station; another phone or the BLUETTI app may be holding the link, or the tablet is too far away. |
| Error mentioning `region` | `air_raid.region` doesn't match. The error lists the valid names; copy one exactly. |
| Bot silent | `hubctl logs hub-bot 50`. Common causes: wrong token, your chat id isn't in `allowed_chat_ids`, or the bot is running on two devices (Telegram allows one). |
| Bot `/status` shows a Syncthing error | Wrong `api_key`, or Syncthing's GUI address changed. The default is `https://127.0.0.1:8384`; some setups use `http://`. |
| `ssh home-tab` fails | Tailscale is off on the PC or the tablet, or sshd is down (`hubctl status` in Termux on the tablet). |

---

## Bonus: doing it from the PC with ADB

With **USB debugging**, you (or Claude Code on this PC) can do most of Parts 3–4 and 7 from the PC: install apps, change settings, remove bloat, push files and take screenshots. adb is already installed here:
`C:\Users\Oleksandr\AppData\Local\Android\Sdk\platform-tools\adb.exe`

### Connect
1. Turn on Developer options (Part 4.4) → **USB debugging: on**.
2. Connect the tablet to the PC with a USB cable → on the tablet, tick *Always allow from this computer* → **Allow**.
3. On the PC:
   ```powershell
   $adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
   & $adb devices -l      # should list the tablet as "device"
   ```

### Useful commands (run in PowerShell with `$adb` set as above)
```powershell
# --- settings from Part 4 ---
& $adb shell settings put global stay_on_while_plugged_in 7                # Stay awake while charging
# Exempt the hub apps from battery optimisation and background limits
foreach ($p in "com.termux","com.termux.boot","com.termux.api","com.github.catfriend1.syncthingfork","com.tailscale.ipn","de.ozerov.fully","ua.ppsmonitor") {
  & $adb shell dumpsys deviceidle whitelist +$p
  & $adb shell cmd appops set $p RUN_ANY_IN_BACKGROUND allow
}

# --- remove bloat for this user only (reversible: adb shell cmd package install-existing <package>) ---
foreach ($p in "com.samsung.android.game.gamehome","com.samsung.android.bixby.agent","com.microsoft.skydrive",
               "com.netflix.mediaclient","com.samsung.android.kidsinstaller","com.samsung.android.app.spage") {
  & $adb shell pm uninstall -k --user 0 $p
}

# --- install APKs downloaded on the PC (F-Droid, Termux, Termux:Boot, Syncthing-Fork) and your PPSMonitor build ---
& $adb install "$env:USERPROFILE\Downloads\F-Droid.apk"
& $adb install -r "$env:LOCALAPPDATA\PPSMonitor\android\PPSMonitor.apk"

# --- copy the Hub folder directly (an alternative to Syncthing for the first deployment) ---
& $adb push C:\Users\Oleksandr\source\repos\tab-hub /sdcard/Hub

# --- look at the tablet from the PC ---
& $adb exec-out screencap -p > shot.png             # screenshot
& $adb shell dumpsys battery                        # level, temperature (tenths of °C), health
& $adb shell wm size                                # 2560x1600 on the Tab S5e
& $adb forward tcp:8022 tcp:8022                    # then: ssh -p 8022 localhost  (Termux over USB)
```

### Screen mirroring and control from the PC
`winget install Genymobile.scrcpy`, then run `scrcpy`. The tablet's screen appears in a window on the PC and you can use it with mouse and keyboard, which is handy for Fully Kiosk settings while the tablet is on its stand.

### ADB over the network (through Tailscale)
While connected by USB: `& $adb tcpip 5555`. Then unplug and run `& $adb connect home-tab:5555`. This lasts until the next reboot.
**Security:** anyone who can reach port 5555 can control the tablet. Only do this over Tailscale or your home network, and switch it off afterwards with `& $adb usb`.

### What needs your own hands anyway
Google sign-in, Tailscale login, Android permission dialogs ("Allow all files access", VPN consent), and the first scan of QR codes.
