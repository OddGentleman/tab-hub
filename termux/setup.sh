#!/data/data/com.termux/files/usr/bin/bash
# Home hub (Galaxy Tab S5e) - Termux setup (dashboard + Navidrome + SSH), safe to run more than once.
#
#   1st run : installs packages, writes service + boot scripts
#   then    : type `exit`, swipe Termux away, open it again (starts the service manager)
#   2nd run : enables and starts the services
#
# Usage:  bash ~/storage/shared/Hub/termux/setup.sh
#         HUB_MUSIC=/storage/XXXX-XXXX/Music bash ...   (choose the music folder yourself)
set -euo pipefail

HUB="$HOME/storage/shared/Hub"
SV="$PREFIX/var/service"
TOML="$HOME/.config/navidrome/navidrome.toml"
# Music goes on the microSD card (e.g. /storage/1A2B-3C4D) when one is in, otherwise in internal storage.
# (Termux may not list /storage itself, so the mount table is read instead.)
CARD=$(grep -oE ' /storage/[0-9A-F]{4}-[0-9A-F]{4} ' /proc/self/mounts 2>/dev/null | head -n 1 | tr -d ' ' || true)
MUSIC="${HUB_MUSIC:-${CARD:+$CARD/Music}}"
MUSIC="${MUSIC:-/storage/emulated/0/Music}"

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }

if [ ! -d "$HOME/storage/shared" ]; then
  echo "Shared storage is not linked yet. Run:  termux-setup-storage  (tap Allow), then re-run this script."
  exit 1
fi
if [ ! -f "$HUB/dashboard/server.py" ]; then
  echo "Dashboard files not found in $HUB/dashboard - finish the Syncthing 'Hub' folder step first."
  exit 1
fi

say "Updating packages"
export DEBIAN_FRONTEND=noninteractive
pkg update -y
pkg upgrade -y -o Dpkg::Options::="--force-confold"

say "Installing python, navidrome (+ffmpeg, taglib), termux-services, openssh, termux-api"
pkg install -y python navidrome termux-services openssh termux-api
pip install --upgrade --quiet tzdata   # time-zone database for the dashboard

# ---------------------------------------------------------------- dashboard config
if [ ! -f "$HUB/dashboard/config.json" ]; then
  cp "$HUB/dashboard/config.example.json" "$HUB/dashboard/config.json"
  say "Created $HUB/dashboard/config.json from the example - edit it (location, calendars)."
fi

# ---------------------------------------------------------------- dashboard service
say "Writing dashboard service"
mkdir -p "$SV/dashboard/log"
cat > "$SV/dashboard/run" <<EOF
#!$PREFIX/bin/sh
exec 2>&1
exec python "$HUB/dashboard/server.py" --config "$HUB/dashboard/config.json"
EOF
chmod 700 "$SV/dashboard/run"
ln -sf "$PREFIX/share/termux-services/svlogger" "$SV/dashboard/log/run"

# ---------------------------------------------------------------- navidrome
say "Writing Navidrome config and service"
mkdir -p "$HOME/.config/navidrome" "$HOME/.local/share/navidrome"
if [ ! -f "$TOML" ]; then
  cat > "$TOML" <<EOF
# Navidrome settings - https://www.navidrome.org/docs/usage/configuration-options/
MusicFolder = "$MUSIC"
DataFolder  = "$HOME/.local/share/navidrome"
Address     = "0.0.0.0"
Port        = 4533
LogLevel    = "info"
# re-scan for new music synced in by Syncthing
Scanner.Schedule = "@every 30m"
# no anonymous usage statistics
EnableInsightsCollector = false
# keep the default session long so TV/car clients don't log out
SessionTimeout = "168h"
EOF
else
  # An existing config is kept, music folder included.
  cur=$(sed -n 's/^MusicFolder *= *"\(.*\)".*/\1/p' "$TOML" | head -n 1)
  if [ -n "$cur" ]; then MUSIC="$cur"; fi
fi
say "Navidrome music folder: $MUSIC"
# Termux may not write to the card; Syncthing creates the folder there when the Music folder first syncs.
if [ ! -d "$MUSIC" ] && ! mkdir -p "$MUSIC" 2>/dev/null; then
  echo "    Not there yet: share the Music folder to $MUSIC in Syncthing (GUIDE.md 6.5); Navidrome starts scanning once it exists."
fi
mkdir -p "$SV/navidrome/log"
cat > "$SV/navidrome/run" <<EOF
#!$PREFIX/bin/sh
exec 2>&1
exec navidrome --configfile "$TOML"
EOF
chmod 700 "$SV/navidrome/run"
ln -sf "$PREFIX/share/termux-services/svlogger" "$SV/navidrome/log/run"

# ---------------------------------------------------------------- Telegram bot (optional)
if [ -f "$HUB/bot/config.json" ]; then
  say "Writing Telegram bot service"
  mkdir -p "$SV/hub-bot/log"
  cat > "$SV/hub-bot/run" <<EOF
#!$PREFIX/bin/sh
exec 2>&1
exec python "$HUB/bot/bot.py" --config "$HUB/bot/config.json"
EOF
  chmod 700 "$SV/hub-bot/run"
  ln -sf "$PREFIX/share/termux-services/svlogger" "$SV/hub-bot/log/run"
else
  say "No $HUB/bot/config.json yet - skipping the Telegram bot (re-run this script after creating it)"
fi

# ---------------------------------------------------------------- hubctl (maintenance helper)
# A wrapper, not a copy: files in shared storage can't be executed, and edits synced from the PC apply at once.
say "Installing hubctl"
printf '#!%s/bin/sh\nexec bash "%s/termux/hubctl.sh" "$@"\n' "$PREFIX" "$HUB" > "$PREFIX/bin/hubctl"
chmod 755 "$PREFIX/bin/hubctl"
mkdir -p "$HOME/.ssh" && touch "$HOME/.ssh/authorized_keys"
chmod 700 "$HOME/.ssh" && chmod 600 "$HOME/.ssh/authorized_keys"

# ---------------------------------------------------------------- start on boot
say "Writing Termux:Boot script"
mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/start-services" <<EOF
#!$PREFIX/bin/sh
# keep the CPU awake for background servers, then start the service manager
termux-wake-lock
. $PREFIX/etc/profile
EOF
chmod 700 "$HOME/.termux/boot/start-services"

# ---------------------------------------------------------------- enable services
if pgrep -f runsvdir >/dev/null 2>&1; then
  say "Enabling services"
  sleep 2
  for s in dashboard navidrome hub-bot sshd; do
    if [ -d "$SV/$s" ]; then sv-enable "$s" || true; fi
  done
  termux-wake-lock || true
  sleep 3
  hubctl status || true
  IP=$(ip -4 addr show wlan0 2>/dev/null | awk '/inet /{print $2}' | cut -d/ -f1 || true)
  cat <<EOF

Done.
  Dashboard : http://localhost:8080          (open it in Fully Kiosk Browser)
  Navidrome : http://${IP:-<tablet-ip>}:4533  or  http://home-tab:4533 via Tailscale
  SSH       : ssh -p 8022 $(whoami)@${IP:-<tablet-ip>}   (set a password first with: passwd)
  Logs      : tail -f $PREFIX/var/log/sv/dashboard/current
EOF
else
  cat <<EOF

Packages and scripts are in place.
NEXT: type  exit , swipe Termux away from recent apps, open Termux again,
      then run this script once more to enable and start the services.
EOF
fi
