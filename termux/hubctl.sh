#!/data/data/com.termux/files/usr/bin/bash
# hubctl - one entry point for looking after the home hub (Galaxy Tab S5e).
# Used by you in Termux and by Claude Code from the PC:  ssh home-tab hubctl health
# Installed as $PREFIX/bin/hubctl by setup.sh (a wrapper, so Syncthing updates apply at once).
set -uo pipefail

HUB="$HOME/storage/shared/Hub"
SV="$PREFIX/var/service"
export SVDIR="$SV"   # set by termux-services only in login shells; `ssh home-tab hubctl ...` has none
LOGS="$PREFIX/var/log/sv"
ALL="dashboard navidrome hub-bot sshd"

services() { for s in $ALL; do [ -d "$SV/$s" ] && echo "$s"; done; }
# The microSD card's root (e.g. /storage/1A2B-3C4D), empty without one.
# Read from the mount table: Termux may not list /storage itself.
card() { grep -oE ' /storage/[0-9A-F]{4}-[0-9A-F]{4} ' /proc/self/mounts 2>/dev/null | head -n 1 | tr -d ' '; }

usage() {
  cat <<EOF
hubctl status                 service states
hubctl health                 full check: services, endpoints, battery, storage, updates, recent errors
hubctl logs <service> [n]     last n log lines (default 50); services: $(services | tr '\n' ' ')
hubctl restart <service|all>  restart a service
hubctl update                 upgrade Termux packages and restart services
hubctl dashboard-test         print the dashboard's data once (no server needed)
hubctl bot-test               print every bot reply and one round of checks (sends nothing)
EOF
}

case "${1:-help}" in
  status)
    sv status $(services)
    ;;
  health)
    echo "== services";  sv status $(services)
    echo; echo "== endpoints"
    curl -s -m 5 -o /dev/null -w "dashboard  http %{http_code}\n" http://127.0.0.1:8080/healthz || echo "dashboard  DOWN"
    curl -s -m 5 -o /dev/null -w "navidrome  http %{http_code}\n" http://127.0.0.1:4533/ping   || echo "navidrome  DOWN"
    curl -s -m 5 -o /dev/null -w "ppsmonitor http %{http_code}\n" http://127.0.0.1:8765/status || echo "ppsmonitor DOWN (PPSMonitor app: sharing or background monitoring off?)"
    echo; echo "== tablet battery"
    if command -v termux-battery-status >/dev/null; then
      timeout 15 termux-battery-status 2>/dev/null | tr -d '\n ' ; echo
    else echo "termux-api not installed"; fi
    echo; echo "== storage"
    df -h /storage/emulated/0 2>/dev/null | tail -n 1 | sed 's/^/internal  /'
    c=$(card)
    if [ -n "$c" ]; then df -h "$c" 2>/dev/null | tail -n 1 | sed 's/^/card      /'; else echo "card      none found"; fi
    m=$(sed -n 's/^MusicFolder *= *"\(.*\)".*/\1/p' "$HOME/.config/navidrome/navidrome.toml" 2>/dev/null | head -n 1)
    if [ -n "$m" ]; then
      if [ -r "$m" ]; then echo "music     $m"; else echo "music     $m NOT READABLE (card missing, or run termux-setup-storage)"; fi
    fi
    echo; echo "== memory";  free -m 2>/dev/null | head -n 2
    echo; echo "== uptime";  uptime 2>/dev/null || cat /proc/uptime
    echo; echo "== package updates"
    timeout 90 apt-get update -qq >/dev/null 2>&1
    n=$(apt list --upgradable 2>/dev/null | tail -n +2 | wc -l)
    echo "$n package(s) can be upgraded"
    [ "$n" -gt 0 ] && apt list --upgradable 2>/dev/null | tail -n +2 | cut -d/ -f1 | head -n 20 | sed 's/^/  /'
    echo; echo "== recent errors (last 5 per service)"
    for s in $(services); do
      f="$LOGS/$s/current"
      [ -f "$f" ] || continue
      e=$(grep -i -E "error|fail|exception|traceback|panic" "$f" | tail -n 5)
      [ -n "$e" ] && { echo "-- $s"; echo "$e"; }
    done
    echo; echo "== versions"
    python --version 2>&1; navidrome --version 2>/dev/null | head -n 1
    ;;
  logs)
    s="${2:?usage: hubctl logs <service> [lines]}"
    tail -n "${3:-50}" "$LOGS/$s/current"
    ;;
  restart)
    s="${2:?usage: hubctl restart <service|all>}"
    if [ "$s" = all ]; then sv restart $(services | grep -v sshd); else sv restart "$s"; fi
    ;;
  update)
    export DEBIAN_FRONTEND=noninteractive
    pkg update -y && pkg upgrade -y -o Dpkg::Options::="--force-confold"
    pip install --upgrade --quiet tzdata
    sv restart $(services | grep -v sshd)
    sleep 3; sv status $(services)
    ;;
  dashboard-test)
    python "$HUB/dashboard/server.py" --config "$HUB/dashboard/config.json" --dump
    ;;
  bot-test)
    python "$HUB/bot/bot.py" --config "$HUB/bot/config.json" --dry-run
    ;;
  *)
    usage
    ;;
esac
