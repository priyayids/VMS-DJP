# Update 2026-12-31 (Windows native server, schema 0017 to 0019)

Steps for the site: [DEPLOY-PLAN.txt](DEPLOY-PLAN.txt) (copied to the USB disk as is).

| Path | What |
|---|---|
| `build.sh` | Builds `artifact/` (compiled backend, web, `vms.ps1`, manifest, checksums) and `kiosk/agent/`, `kiosk/set-hostname.ps1` |
| `apply-update.cmd` / `.ps1` | Server update, run as Administrator. Stops unless the live schema is 0017 |
| `copy_building_settings.py` | Run by the update with the old backend: copies Kartu Visitor settings saved on the old admin page into `.env` (0019 drops that table) |
| `change-ip.cmd` / `.ps1` | Moves the server to a new IP: `.env` and the web service XML, then prints what is outside the server |
| `kiosk/kiosk-update.cmd` / `.ps1` | Kiosk: replaces the agent code in `C:\VMS\agent`, restarts its task |
| `kiosk/paint-fix.cmd` / `.ps1` | Kiosk: logs what opens Paint on a scan (`diagnose`), switches it off (`fix`, `fix -DisableWia`), `undo` |

Build from the repo root: `deploy/update-2026-12-31/build.sh`. Rehearsed on the Server 2022 rehearsal VM
(2026-12-31): update with Kartu Visitor already in `.env` (record counts, `.env`, Caddyfile and web service
unchanged), live updates stream, watchdog run, kiosk update, `change-ip.ps1` to another IP and back,
`set-hostname.ps1`, `paint-fix.ps1` diagnose/fix/undo (no real scan: Paint started by hand). The copy from the admin page and the 0019 downgrade were tested on Linux against the
staging-era code.
