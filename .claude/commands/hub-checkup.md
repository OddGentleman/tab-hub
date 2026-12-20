---
description: Health check of the home hub (Galaxy Tab S5e) over SSH, with fixes on request
argument-hint: "[update]"
allowed-tools: Bash(ssh home-tab hubctl status:*), Bash(ssh home-tab hubctl health:*), Bash(ssh home-tab hubctl logs:*), Bash(ssh home-tab hubctl dashboard-test:*), Bash(ssh home-tab hubctl bot-test:*)
---
Check the home hub (Galaxy Tab S5e) and report back. CLAUDE.md in this folder describes the system.

1. Run `ssh home-tab hubctl health`.
   - If SSH fails, say so and suggest the likely cause: tablet offline or asleep, Tailscale off on this PC (`tailscale status`), or sshd down. Offer the USB/adb route from CLAUDE.md. Stop here.
2. Report briefly:
   - services that are not `run:`, or endpoints that are not `http 200` (`ppsmonitor` down means the PPSMonitor app stopped sharing station data);
   - tablet battery temperature (warn at 40 °C or above) and charge (it should hover around 85% if *Protect battery* is on);
   - storage use of internal storage and the microSD card (warn at 85% or above, or under 2 GB free on internal storage). Warn loudly if the card is `none found` or the music folder is `NOT READABLE`: music and backups live on the card;
   - how many package updates are pending;
   - errors in the logs. For any service with errors, read more with `ssh home-tab hubctl logs <service> 100` and explain the cause.
3. If the dashboard or bot look wrong, run `ssh home-tab hubctl dashboard-test` or `bot-test` to see what they produce.
4. Fixes:
   - If the arguments contain `update` and updates are pending, run `ssh home-tab hubctl update`, then `hubctl health` again, and report.
   - Otherwise propose fixes, such as restarting a service, `hubctl update`, or a code change in this folder, and ask before doing anything that changes the tablet.
   - Code fixes go into this folder on the PC. Test them locally as CLAUDE.md describes; Syncthing delivers them.

Arguments: $ARGUMENTS
