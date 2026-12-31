# Update 2026-12-31 (Windows native server, schema 0017 to 0019)

Steps for the site: [DEPLOY-PLAN.txt](DEPLOY-PLAN.txt) (copied to the USB disk as is).

| Path | What |
|---|---|
| `build.sh` | Builds `artifact/` (compiled backend, web, `vms.ps1`, manifest, checksums) and `kiosk/agent/`, `kiosk/set-hostname.ps1` |
| `apply-update.cmd` / `.ps1` | Server update, run as Administrator. Stops unless the live schema is 0017. With `artifact/legacy/`: then empties the test data and imports the old VMS data in one transaction (rerun at 0019 does only that, once) |
| `copy_building_settings.py` | Run by the update with the old backend: copies Kartu Visitor settings saved on the old admin page into `.env` (0019 drops that table) |
| `build.sh --legacy <folder>` | Also packs the old VMS data (from `deploy/legacy/collect-old.cmd`) into `artifact/legacy/`: the old tables as a PostgreSQL schema, the photos, a trial import's counts. Personal data: `artifact/` is git-ignored |
| `change-ip.cmd` / `.ps1` | No argument: adds 10.247.251.7 (the old server's IP) beside the current IP, stops if it is in use or the card is DHCP; with an IP: moves to it (asks). Then `.env`, the web service XML, and what is outside the server |
| `update-web/apply-web-update.cmd` / `.ps1` | Web-only update (pages in `web\`): checks SHA256SUMS, needs schema 0019, backs up `web\` to `update-backups\<stamp>-web`, no restart. Put a `web/` build and its SHA256SUMS beside it |
| `building-hosts/` | VMS server, over SSH as root: adds our IPs to the building server's `/etc/hosts` and runs `flush-hosts` (Kartu Visitor error 2013 after an IP change); README has the 3 console lines |
| `building-check/check-visit.cmd` | VMS server: the kiosk's Kartu Visitor lookup step by step for one visitorID (read only), sets `VMS_BUILDING_AREA_ID` to that visit's area if it differs (backup, API restart), report beside itself without names or ID numbers |
| `desk-pc/add-vms-name.cmd` | Desk PC: `vms-djp` / `vms.djp.local` -> 10.247.251.7 in hosts, installs the server's CA after a fingerprint check (no "not secure" warning in Edge/Chrome) |
| `kiosk-url/` | Windows kiosk installer that reads the kiosk link from `url.txt`; goes in a folder with `deploy/kiosk-windows` (incl. `offline/`, UsbDk, libusb wheels) and `agent/` |
| `kiosk/kiosk-update.cmd` / `.ps1` | Kiosk: replaces the agent code in `C:\VMS\agent`, restarts its task |
| `kiosk/paint-fix.cmd` / `.ps1` | Kiosk: logs what opens Paint on a scan (`diagnose`), switches it off (`fix`, `fix -DisableWia`), `undo` |

Build from the repo root: `deploy/update-2026-12-31/build.sh`. Rehearsed on the Server 2022 rehearsal VM
(2026-12-31): update with Kartu Visitor already in `.env` (record counts, `.env`, Caddyfile and web service
unchanged), live updates stream, watchdog run, kiosk update, `change-ip.ps1` to another IP and back,
`set-hostname.ps1`, `paint-fix.ps1` diagnose/fix/undo (no real scan: Paint started by hand). The copy from the admin page and the 0019 downgrade were tested on Linux against the
staging-era code.
