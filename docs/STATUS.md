# Project status

Last updated: 2026-12-21. Version 0.4.0 (`VERSION`) on branch `dev`; `main` is still 0.3.0 (`3ac71b9`, PR #1).
Demo: `https://demo-vms.app-cube.tech` runs 0.4.0 (see `deploy/README.md` → Demo instance).

## Where it stands
All five build steps are done, reviewed and on `main`:

| Step | What | Ledger |
|---|---|---|
| 1 | Backend foundation (FastAPI, PostgreSQL, RBAC, visits, audit) | `superpowers/ledgers/2026-10-28-backend-foundation.md` |
| 2 | Legacy import (`vms-import`) | `superpowers/ledgers/2026-10-28-legacy-import.md` |
| 3 | Scanner agent + offline OCR | `superpowers/ledgers/2026-10-28-scanner-ocr.md` |
| 4 | Kiosk and admin on the API | `superpowers/ledgers/2026-10-28-frontend-wiring.md` |
| 5 | Deployment: Windows server, Ubuntu kiosks | `superpowers/ledgers/2026-11-09-deploy.md` |

Each ledger lists every ruling, every review finding and every minor item deferred (35 in total).

0.4.0 (on `dev`, details in `CHANGELOG.md`) adds:
- The integration API for the building-floor VMS (`docs/integration-api.md`): options, image uploads, lookup and
  visit registration, behind API keys, with one response envelope and its own docs page.
- Daftarkan Tamu (employees register their guests in the admin).
- Access Keys in the admin: kiosk tokens and API keys, with IP limits.
- Rate limits, a scheduled cleanup of temporary images, and the caller's IP on every audit row.
- Identity types as a table (`id_type_id` everywhere).
- Server-side paging on every admin table, soft delete for users and Master Data.
- The per-check-in report, the kiosk form rules, and "Seksi PERKASA" naming.

Tests on 2026-11-15:
- Backend: 311 unit tests passed. Agent: 13 passed. Ruff (lint and format) and pyright: clean.
- Frontend: type check and production build clean (the project has no linter).
- Migrations: upgrade to 0013 on a database filled with demo data, downgrade to 0005 (the demo's schema before this
  release) and upgrade again, with no rows lost; 0012 was also run on a copy of the real dev data first (identity-type
  counts unchanged).
- Kiosk end-to-end smoke test: passed (8 checks). Admin end-to-end test (all pages, roles, Daftarkan Tamu, Access
  Keys): passed (33 checks).
- The real `deploy/demo/reseed.sh` against a scratch database: wiped, kept the identity types, reseeded.

## Since 0.4.0 (committed on `dev`, not released; 2026-11-28)
- **Kartu Visitor gedung** (`docs/building-db.md`): the kiosk reads the building-floor VMS database, read only, by
  the badge number the visitor types; our own data wins for known visitors. Manual entry asks the ID number first and
  skips the card photo when one is on file; "Lainnya" is no longer offered on the kiosk. Migration `0014`. Mock
  building database: `deploy/dev/building-db/`. The lookup shows the full name, NIK, phone and photo (owner's
  decision, covered by the user agreement); capped at 30 a minute and 200 a day per kiosk, every lookup logged.
- **Log Aktivitas export** to Excel; the sentence is built by the server (`app/audit/describe.py`).
- **Monthly maintenance (PM/CM) and security reports** (`docs/operations.md`, migration `0015`), JSON request logs,
  `vms.ps1` tools and the `tools.cmd` menu, `building-setup` / `check-building`.
- **Schema renames**, migration `0016` (`docs/schema-naming.md`). The dev database is at `0016`.
- **Offline install** for a site without internet (`deploy/OFFLINE.md`, `deploy/offline/build-bundle.sh`) and a
  **Windows kiosk** (`deploy/kiosk-windows/`) whose scanner agent uses WIA with a button fallback.

## Since 2026-12-11 (on `dev`)
- **Native Windows server** (`deploy/server-windows/README.md`): the site server is a Windows Server 2022 VM, where
  Docker Desktop does not run, so `vms.ps1` now installs PostgreSQL 16, the Python API and Caddy as Windows services
  (WinSW for the API and Caddy) from the offline bundle. Same commands and menu as before. The Docker files stay for
  the Linux demo. `vms-admin migrate` and `building-layout` added; `check-building` saves the building table layout.
- Rehearsed on a Windows 11 Pro machine (192.168.55.53) on 2026-12-18, from the real offline bundle: clean install,
  HTTPS with the local CA from another PC, OCR on a KTP image (same result as Linux), health, backup (manual and the
  SYSTEM task), restore, report, restart, Kartu Visitor against the mock (SFTP and HTTP images, badge lookup through
  the kiosk API), services back after a reboot. Found and fixed on the way: `-File` launches cannot create services
  (error 1783), a second uvicorn worker failed at boot (now one process), and several PowerShell 5.1 argument bugs.
  The install's questions after the database step were answered by hand in the rehearsal (piped answers do not
  reach them); on site someone types them.

- **Rehearsed on Windows Server 2022** (2026-12-19): two VMs on the site's subnet (Server 2022 without internet, and
  an Ubuntu 25.04 copy of the building server), `install.cmd` started from the desktop with UAC on, answers typed by
  hand. Passed: install, `building-setup`, `scripts/check_rehearsal.py` (scan with OCR, badge lookups, approve, check
  in/out, report), backup, legacy cutover, reboot of both. Images passed over http, https (certificate trusted in
  Windows), sftp (password, key, pinned host key) and inline. Not working: a Windows share (`file`) that needs a login,
  since the API service cannot use a stored one.
- Found and fixed there: `install.cmd` did nothing when double-clicked (quoting); `start`, `stop` and `tools.cmd` did
  not ask for administrator rights; the suggested data drive could be a DVD or setup disk; the offline bundle
  contained the developer's `backend/.env`.
- **Made for a site without remote help** (2026-12-19): `vms.ps1 preflight` (runs first in `install`, changes nothing),
  `vms.ps1 support` (one zip to take home, passwords masked), `logs\install-screen.log`, and
  `deploy/building-fix-sftp.sh` for the building server (backup, automatic restore, `--undo`). Rehearsed as a true first
  install into empty folders, including one that broke halfway and was started again.
- **Kiosk installers rehearsed offline** (2026-12-19): Linux in an Ubuntu 24.04 container without a desktop; Windows on
  the Server 2022 VM, driver included. Fixed in the Windows one: it could never fetch our certificate (PowerShell 5.1
  cannot run a script block as certificate callback), it hung after the Plustek setup (tray programs stay running), and
  a second run offered to uninstall the driver.
- **Legacy cutover script**: `deploy/legacy/migrate.sh` (guide beside it) adds the old data to a backup of the new
  server, so its users, kiosks and visits are kept. Run on the 2026-10-21 data.

Tests on 2026-11-28: backend 364 passed, agent 28 passed; ruff and pyright clean; frontend build clean; both e2e
scripts passed. A three-agent QA pass (backend, browser UI, deploy) found about 30 issues; all fixed except the two the
owner decided to keep (badge lookup data, no Linux server tools).

Not tested yet, needs the site or hardware:
- the real building database and its image server. Surveyed on site 2026-12-11: real formats in the code (area
  `A-0003`, badge `VST-0016`, image paths), read-only DB account works; SFTP fix, HTTP test and our-server setup
  still to do: `deploy/BUILDING-SERVER-RECON.md` "Progress";
- the Windows scanner agent on a real D600 Plus (`deploy/kiosk-windows/README.md` §5);
- the full offline bundle with the kiosk parts (the server part was built and installed on 2026-12-18).

- **Server program moved out of the bundle** (2026-12-20): `install` copies it to `C:\Program Files\DJP VMS` (compiled
  API, administrators only) and the bundle can be deleted afterwards. The bundle no longer holds backend, frontend or
  docs sources; `build-bundle.sh --refresh` updates an existing one without downloads. Backups run nightly (14 daily,
  12 monthly). `building-setup` has the site's values as defaults and opens the outgoing ports; `-` turns it off.
  `restart` issues a new certificate (one made under a wrong clock was kept). Rehearsed on the Server 2022 VM: update
  of the old layout, clean install from a read-only bundle, interrupted and resumed, repeated, bundle deleted, reboot,
  nightly task as SYSTEM with clean-up, restore, building link, desktop launchers, `check_rehearsal.py`.

## Site install (2026-12-21)
- Server installed natively on Server 2022 (10.247.251.199). `install.cmd` crashed on `import rapidocr_onnxruntime`
  (0xC0000005): the old VC++ runtime counted as installed. Fixed by running the bundled `vc_redist.x64.exe` by hand;
  `Install-Runtime` in `vms.ps1` still checks only the registry flag (open).
- Building server: `vms_ro` restricted to sftp (`deploy/building-fix-sftp.sh`); MariaDB stalled on reverse DNS
  (2013 timeouts) until the VMS server was added to its `/etc/hosts`.
- Kiosk: WIA did not find the D600 (driver calls it "Sheetfed Scanner(7C8)") and fed cards out the back. The kiosk now
  scans with the replay driver through UsbDk (`scanner_mode` replay, the default); card returned out the front.
- Open: (1) after the card is grabbed the user still has to click before the scan finishes (page or scanner unclear);
  (2) the UsbDk MSI fails with 1618 when another install runs: the installer should wait and retry; (3) the kiosk
  on site has the WIA fallback with Pages=0, fixed on `dev` after the drive was made.

## Branches
| Branch | Use |
|---|---|
| `main` | Released code. Change it only through a pull request |
| `staging` | Reserved: the version under test on the site, before release |
| `dev` | Day-to-day work; 0.4.0 is here, ready for a pull request to `main` |

## Next steps
**Needs the site or the hardware:**
1. Run `deploy/server-windows/install.cmd` from the offline bundle on the site's Windows Server 2022 VM
   (`deploy/SERVER-2022-CHECKLIST.md`).
2. Run `deploy/kiosk-linux/install.sh` on a real Ubuntu kiosk.
3. Do a real card scan on the Plustek D600 Plus, through the agent and the kiosk.
4. Get a production TLS certificate, or stay on the local CA (`deploy/server-windows/README.md` §5).
5. ~~Give the building-floor VMS vendor `docs/integration-api.md`~~: dropped 2026-12-30, the floor-1 VMS has no
   active vendor; our team configures the integration. The Integration API stays in the code, unused.

**Waiting on data from the client:**
- An NIP card sample, to check the NIP OCR template.
- The 668 legacy visitor images missing from the backup zip.
- A decision on the 53 visitor merges and the 1,319 visitors flagged "Perlu ditinjau". 310 of those have 18-digit
  "KTP" numbers that look like NIP; staff can fix them in Pengunjung → Ubah data.

**Not built yet:**
- Kiosk passport camera screen (mockup P1).
- Passport MRZ fix for the `>` character.
- The admin and kiosk API still answer errors as FastAPI's `{"detail": ...}`; only the integration API uses the
  envelope.

**Before production:** migration `0012` rewrites every visitor row (about 11,958 on the real data): run the upgrade
in a quiet moment, after a backup.

## Resume locally
See `README.md` → "Run everything locally (dev)". The dev database (`deploy/dev/compose.yml`, volume
`deploy_vms-dev-db`) holds the **real imported legacy data**. Do not run UI tests against it. The end-to-end tests
use their own databases, `vms_e2e` and `vms_e2e_admin`; stop the dev API (port 8000) and the scanner agent (8765)
before running them.

## Done 2026-12-31 (on `dev`, not deployed): the user-guide and owner to-do list
Owner's rulings 2026-12-31: every staff member sees full ID numbers; Kartu Visitor settings in `.env` only; floor is a
select with a default; Batal asks first; photos only in monthly backups; a retaken photo replaces the stored one;
badge-number guessing left as is (rate limits and the lookup log stay).
- Kiosk: card shutter enabled only after the first video frame; floor is a select preset to the first floor in Master
  Data order; **Batal** at the bottom right with a confirm dialog; click instead of touch wording; the photo step shows
  the ID card (just scanned, Kartu Visitor image, or the one on file) with **Ambil ulang foto kartu** (face retake
  already existed).
- ID numbers: NIP 5–18 digits, Paspor 5–9, Lainnya 5–30 (message names the dash). `visitor.view_id` removed
  (migration 0018): a detail opens with the full number and the ID card image; each load is still logged
  (VIEW_ID / VIEW_ID_IMAGE). Lists, Excel exports and the kiosk stay masked.
- Login: 10 failed tries per username+IP per 5 minutes (30 per IP kept). Staff session 8 hours.
- Kartu Visitor admin page and `building_setting` removed (migration 0019, which stops if a connection is still saved
  only on the page); `vms.ps1 building-setup` / `check-building` remain.
- Performance review: 1+9 selector loop for uvicorn on Windows, SSE `connect_timeout=5`, live.ts backoff to 60 s;
  3 OCR commits before reading and uses half the cores; 4 daily backups hold the database only (restore of a daily
  keeps the current media); 5 SFTP read timeout 10 s; 7 `vms.ps1 watchdog` task every 5 minutes; 8 agent access log
  off. Not done: 6 (N+1 on the visit list, "fix when convenient").
- Hostname: new installs default `VMS_SITE_ADDRESS` to `vms-djp, <ip>`; kiosks run
  `deploy/kiosk-windows/set-hostname.ps1 -ServerIp <ip>` (README there).

Next deploy: `deploy/update-2026-12-31/` (on the USB disk, steps in its DEPLOY-PLAN.txt). It replaces backend,
web and `vms.ps1`, adds `--loop` to the API service, registers the watchdog task (`vms.ps1 watchdog-task`), copies a
Kartu Visitor connection saved on the old admin page into `.env`, migrates 0017 to 0019, rolls back by itself on
failure. Rehearsed on the Server 2022 VM 2026-12-31 (connection already in `.env`; the copy from the page and the
downgrade tested on Linux against the staging-era code). Not tested: the double-click launchers, a forced rollback
on Windows. `change-ip.ps1` moves the server to a new IP (`.env` + web service XML) and lists the outside steps (DNS
or kiosk hosts, building server `/etc/hosts` for the MariaDB reverse-DNS stall). Also:
- Admin: put "Lantai 2- DC DJP" first in Master Data → Lantai, so it is the kiosk default.
- To use the name `vms-djp`: `change-ip.ps1` with the current IP adds it; then a DNS record, or `set-hostname.ps1`
  per kiosk (that script failed to parse until eaa5c77).
- Windows kiosk Paint on every scan: still open. On site run `update-2026-12-31/kiosk/paint-fix.cmd` (diagnose logs
  who starts Paint), then `paint-fix.cmd fix` / `fix -DisableWia`; `undo` restores. Tested on the VM without a real
  scan. Only if it fails: have the agent close Paint.
- Left as is (owner's ruling): the raw "Terjadi kesalahan (invalid_number)." text in admin forms, and required-field
  messages that follow the browser language.

## Old VMS cutover in the 31 Dec update (2026-12-31, on `dev`, not deployed)
Owner's decisions: the old-server copy of 2026-12-31 14:32 is final; the update empties the new server's test data
(visitors, visits, attendance, photos, audit log incl. Kartu Visitor lookups, companies) and imports the old data;
accounts, kiosks, masters, settings stay; an old username or master name already on the new server is not added
again (the new-server one is used); the 2018 PHP-era photos and photos only in old backups are left out; afterwards
the new server takes the old IP 10.247.251.7.
- `deploy/legacy/collect-old.cmd`: run on the old server (live app `E:\djp-vms\djp-vms-2026-12-21\djp-vms`), writes
  `old.sql` + `images\visitor` beside itself. Collected: 11.1 MB dump, 3,609 files.
- `app.legacy.to_pg`: legacy MySQL tables -> a PostgreSQL schema; `vms-import --source-schema legacy
  --clear-transactions` imports from it on the server (no MySQL there). Test: importing from the copy equals
  importing from MySQL (counts, row outcomes, data).
- `update-2026-12-31/build.sh --legacy <folder>` packs it (with a trial import); `apply-update.ps1` step g: backup,
  load, clear + import in one transaction, drop the schema; a rerun at 0019 does only that step, and never after a
  successful import (marker `legacy-imported-2026-12-31.txt`).
- `vms.ps1 backup`: a second backup in the same minute reused the first one's folder and its clean-up deleted it;
  now the name gets seconds.
- `change-ip.cmd` without arguments adds 10.247.251.7 beside the current IP (refuses if it answers or the card is DHCP;
  SkipAsSource keeps outgoing traffic, and the building server's view, on .199).
- Rehearsed on the Server 2022 VM from schema 0017 with the real data: whole update 60 s, counts as in the build's
  trial import (3,321 visitors, 12,420 visits, 7,336 attendance, 1,393 photo files, 21,788 audit), accounts/kiosks/
  floors kept, admin login and an imported ID card served; retry path and the refusal after import; change-ip
  refusal on DHCP and on an IP in use, add on a fixed address with https on the new IP, then reverted.
  Not tested: the double-click launchers of apply-update and change-ip on the real server (collect-old.cmd did run
  on the old Server 2012).

## Site day 2026-12-31 (deployed: update 0017 -> 0019 with the old data, IP .7 added)
- The first USB stick corrupted files on write (exFAT, pulled without Eject): reformatted, the update now travels
  as one zip with a .sha256, every copy is read back from a fresh mount before handing it over.
- After the IP move: Kartu Visitor 2013 timeout again (building MariaDB reverse DNS): fixed by adding
  10.247.251.7 to the building server's /etc/hosts (`deploy/update-2026-12-31/building-hosts/`).
- Kartu Visitor 404: `building-check/check-visit.cmd` runs the kiosk lookup step by step. Real visit 1606 (code
  0289, area A-0003): settings correct, 404 only because the lobby had checked it out. Still to see on site: one
  open visit found from the kiosk.
- Daftarkan Tamu did not prefill the stored ID card photo (the API sent it, `Invite.tsx` ignored it): fixed,
  shipped as `update-web-2026-12-31` (pages only); e2e_admin checks it.
- `scripts/e2e_admin.py`: two reveal-button clicks removed (the button went with 2f3d124); `log_flow` still
  fails on the busier log page, fix it.
- Desk PCs: `desk-pc/add-vms-name.cmd` (hosts + CA). Kiosk: `djp-kiosk-windows` reads the link from url.txt.
- Not committed at the end of the day: Invite fix, e2e changes, desk-pc, building-hosts, building-check,
  the web update script (`update-web/`) and the kiosk url.txt installer (`kiosk-url/`, put beside a copy of
  deploy/kiosk-windows + agent + the offline wheels/UsbDk, as on the USB disk).

## TODO: Kartu Visitor integration, next deploy (noted 2026-12-30, from the integration report)
Kept out of the integration report for management (owner's decision); fix on the next deploy:
- On site, from the VMS server: confirm port 8022 is reachable, run `check-building` until "Images: sftp" works,
  pin the SFTP host key.
- Acceptance test with a real active lobby badge: one known visitor (our data wins) and one new visitor.
- Confirm the network firewall between the two subnets allows the VMS server to reach the building server on
  3306 (MariaDB) and 8022 (SFTP).
- Badge numbers are short and sequential (VST-0001…), so someone at the kiosk could guess today's numbers and see
  another visitor's full data (owner chose to show it; limits are 30/min, 200/day per kiosk, every lookup logged).
  Reviewed 2026-12-31: owner keeps it as is.
- `Install-Runtime` in `vms.ps1` checks only the VC++ registry flag, not its version (already open, see Site install).
- Restrict the MariaDB user `vms_ro` from host `'%'` to the VMS server's IP (`RENAME USER`).
- Confirm which lobby image folder holds the full ID card (`card` vs `face`, expect about 1000x630 px).
- Optional: limit the SFTP account's read access to `area_3` (it can read five areas today).
- `check-building` prints a sample photo path that contains the visitor's name, although `docs/building-db.md`
  says it never shows names: mask the file name or fix the doc.
- Confirm from records (only in install notes): the 21 Dec real-data lookup matched A-0003 / empty instansi / VST-,
  and the lobby writes the checkout time to `visitor_checkOut`.
- Write the personal-data security document (UU PDP) and data classification (see engineering flow below).

## TODO: engineering flow (noted 2026-11-27, not started)
Run the `project-kit` skill here first, before other repos (gap report only, then decide). Highest gaps: written
security doc (personal data: NIK, phone, photo under UU PDP), data classification, rollback plan, release checklist.
