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

## TODO: from the user-guide shoot (noted 2026-12-30, not started)
Found while capturing the user guide (`~/Documents/vms-djp/panduan-pengguna/ISSUES.md`); owner's rulings:
- Kiosk card camera: "Ambil foto kartu" is enabled before the first video frame; an early press sends an empty
  image, the server answers `invalid_image` and the kiosk shows "Kartu tidak terbaca" (`CardCamera.tsx`). Disable
  it until the video plays.
- Kartu Visitor on the kiosk: after the face photo, also show the ID card photo.
- ID numbers: drop the reveal restriction everywhere; the full ID number shows by default when a detail opens
  (owner's request).
- Kiosk form, building/floor field: replace with a better control (radio group with a default, or a select);
  choose which later.
- Admin Kartu Visitor page (Pengguna & Role > Kartu Visitor, settings and connection test): remove from the admin
  and move the setup and test into the tools script (`vms.ps1` / `tools.cmd`). Already left out of the user guide.
- Kiosk "Lainnya" ID message says "3–30 huruf/angka" but the field also accepts a dash; make the message match.
- Left as is (owner's ruling): the raw "Terjadi kesalahan (invalid_number)." text in admin forms, and
  required-field messages that follow the browser language.

Added 2026-12-30 (owner's requests; decisions marked "decide" are still open):
- Login lockout (decided 2026-12-30): 10 failed tries per username+IP, reset every 5 minutes (today 5 per 15 min,
  `auth/router.py` LOGIN_FAILS_PER_USER / LOGIN_WINDOW). Keep the 30-per-IP limit. Allows about 120 guesses an
  hour per account vs 20 today; accepted by the owner, passwords are at least 10 characters.
- ID number length (decided 2026-12-30): minimum 5 for NIP, Paspor and Lainnya; maximum kept per type (NIP 18,
  Paspor 9, Lainnya 30); KTP stays exactly 16, SIM stays 14–16. Change `visitors/validation.py`, the
  id_type rows and the kiosk/admin forms together, and the user guide's validation appendix.
- Hostname: a script that maps "vms-djp" to the server's IP (Windows Server VM) in each kiosk's hosts file, to run on
  site. The Caddy certificate must also list "vms-djp", and the kiosk URL must use that name.
- Windows kiosk: Paint opens on every scan. Not started by our agent code; most likely the Plustek or Windows scan
  button event ("start this program"). Find the source first and switch that off; only if it can't be, have the agent
  close it after the scan is posted to the server.
- Performance review done 2026-12-30 (`~/Documents/vms-djp/PERFORMANCE-REVIEW.md`); load is about 10 visits a day,
  so the risks are on the Windows side, not volume:
  1. Live updates on Windows: `events.py` uses psycopg's AsyncConnection, which refuses the ProactorEventLoop that
     uvicorn uses on Windows; `vms.ps1:468` passes no `--loop`. Admin lists likely never refresh themselves and each
     open tab retries every 3 s (`live.ts`), filling err.log. Check on site: search the API err.log for
     "ProactorEventLoop". Fix: `--loop asyncio:SelectorEventLoop` (or a selector policy) plus backoff in `live.ts`.
  2. Paint on scan (above): set "Take no action" for every D600 event (Scanner properties > Events), then script it
     in the kiosk install. Each Paint window also steals focus from the kiosk browser.
  3. OCR: 3–7 s per scan, uses every core, ~670 MB; holds a DB transaction and the kiosk row lock meanwhile
     (`deps.py` updates last_seen_at first). Cap onnxruntime threads, commit before OCR, time it on the server VM.
  4. Backups: a full media.tgz every night, 14 daily + 12 monthly kept; the likeliest way the disk fills in 2–3
     years. Keep media only in monthly backups, or mirror it incrementally.
  5. SFTP image read has no timeout (`building/source.py:187`): a stalled building server hangs the request.
  6. Visit list runs ~6 queries per row (`visits/router.py`); fine today, fix when convenient.
  7. No hang watchdog: WinSW restarts the single API process only when it exits, not when it hangs (e.g. from 5).
     Add a health probe that restarts the service when `/api/version` stops answering (`vms.ps1:451-468`).
  8. Kiosk `agent.log` is rotated only when the agent starts (over 2 MB), while uvicorn's access log records the
     2 s `/status` polling on the scan screen (`deploy/kiosk-windows/start_agent.pyw:11-14`, `agent/vms_agent/main.py:102`).
     Rotate by size while running, or turn the access log off.
  9. Each admin live-update stream opens its own PostgreSQL connection without `connect_timeout`
     (`events.py:24-25`); add `connect_timeout=5` together with the fix for 1.
- Session length: normal login 8 hours (today `jwt_ttl_minutes = 240`, 4 hours). "Ingat saya" is already 30 days
  (`jwt_remember_days`).
- Kiosk: add a "back to start screen" button at the bottom right that leaves the form at once; the bottom-left Back
  stays as one step back. Pick the label (e.g. "Batal" / "Kembali ke awal").
- Kiosk wording: the kiosk has a mouse and a physical keyboard, not a touch screen, but `i18n.ts` says "Sentuh untuk
  mulai kunjungan" / "Sentuh kolom untuk mengubah" (and "Touch"/"Tap" in English). Change every touch word to click.
- Kiosk: retake for the photos, and for returning visitors show their stored ID card and face photos with a retake
  option, so they can update their own data.

## TODO: Kartu Visitor integration, next deploy (noted 2026-12-30, from the integration report)
Kept out of the integration report for management (owner's decision); fix on the next deploy:
- On site, from the VMS server: confirm port 8022 is reachable, run `check-building` until "Images: sftp" works,
  pin the SFTP host key.
- Acceptance test with a real active lobby badge: one known visitor (our data wins) and one new visitor.
- Confirm the network firewall between the two subnets allows the VMS server to reach the building server on
  3306 (MariaDB) and 8022 (SFTP).
- Badge numbers are short and sequential (VST-0001…), so someone at the kiosk could guess today's numbers and see
  another visitor's full data (owner chose to show it; limits are 30/min, 200/day per kiosk, every lookup logged).
  Review whether to ask for an extra check (e.g. last 4 digits of the phone) before showing it.
- `Install-Runtime` in `vms.ps1` checks only the VC++ registry flag, not its version (already open, see Site install).
- Restrict the MariaDB user `vms_ro` from host `'%'` to the VMS server's IP (`RENAME USER`).
- SFTP read timeout and an API hang watchdog (see the performance review, items 5 and 7).
- Confirm which lobby image folder holds the full ID card (`card` vs `face`, expect about 1000x630 px).
- Optional: limit the SFTP account's read access to `area_3` (it can read five areas today).
- `check-building` prints a sample photo path that contains the visitor's name, although `docs/building-db.md`
  says it never shows names: mask the file name or fix the doc.
- Confirm from records (only in install notes): the 21 Dec real-data lookup matched A-0003 / empty instansi / VST-,
  and the lobby writes the checkout time to `visitor_checkOut`.
- Write the personal-data security document (UU PDP) and data classification (see engineering flow below).
- (Already listed above: ID card photo after the face photo; admin Kartu Visitor page moves to the tools script.)

## TODO: engineering flow (noted 2026-11-27, not started)
Run the `project-kit` skill here first, before other repos (gap report only, then decide). Highest gaps: written
security doc (personal data: NIK, phone, photo under UU PDP), data classification, rollback plan, release checklist.
