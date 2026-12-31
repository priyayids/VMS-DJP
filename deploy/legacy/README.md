# Moving the old VMS data to the new server

**2026-12-31 cutover:** done through the update bundle, not the office-PC route below: collect with
`collect-old.cmd` (step 1), then `deploy/update-2026-12-31/build.sh --legacy <collected folder>`; the server's
`apply-update.cmd` empties the test data and imports in one transaction (`deploy/update-2026-12-31/DEPLOY-PLAN.txt`).
`migrate.sh` stays for a cutover without an update.

The old system is MySQL 5.7 plus image files on disk. The new server has no MySQL, so `migrate.sh` converts the data on
an office Linux PC (Docker and uv) and produces a backup folder that the new server restores. The old server is only
read. Everything below is personal data (NIK, photos): encrypted USB only, and delete the copies afterwards.

## 1. Take from the old server
Stop the old app first, so no visit is registered after the copy.

**With the script** (old server 10.247.251.7, Windows Server 2012): put `collect-old.cmd` and `collect-old.ps1` on the
USB disk and double-click `collect-old.cmd` (it asks for administrator rights itself). It uses the live app
`E:\djp-vms\djp-vms-2026-12-21\djp-vms` (its visitor folder gets the new photos; `C:\File VMS\...` stopped in July 2024
and its `.env` no longer logs in), reads the DB login from its `.env`, dumps the database and copies
`public\images\visitor`. The result is `vms-old-<date>` beside the script. It only reads; nothing on the server changes.
After a new app release into another folder, change `APP=` in `collect-old.cmd`.
On the office PC, check the copy with `cd vms-old && sha256sum -c --quiet SHA256SUMS`, then go on to step 2; in step 3
use `--dump vms-old/old.sql --images vms-old/images/visitor`.

**By hand**, the same steps:

1. **Database**, on the old server:
   ```
   mysqldump -u root -p --single-transaction --default-character-set=utf8mb4 --result-file=old.sql db_djp_vms
   ```
   `--result-file`, not `>`: in PowerShell, `>` rewrites the file as UTF-16. The last line must say `Dump completed`.
2. **Images**, from the old app's folder:

| Folder | Needed | Why |
|---|---|---|
| `public/images/visitor` | yes | ID cards and face photos. 668 files named in the 2026-10-21 dump were missing from that day's zip |
| `public_files` and `public/doc` (search the whole disk) | yes, if they still exist | 4,141 older photos point there. No copy has been seen yet; the import skips them until it is taught their layout |

Without images the import still works: visitors and visits are complete, and a returning visitor photographs the card
once more.

## 2. Install the new server first, then back it up
After `install.cmd` and the first settings, on the new server: `.\vms.ps1 backup`. Copy the new `..._manual` folder to
the office PC. It carries the admin user, the kiosk tokens and any visit already registered, and the old data is added
to it. **From this backup until step 4, do not use the new system:** the restore replaces its data.

## 3. Convert, on the office PC
```bash
deploy/legacy/migrate.sh --dump old.sql --images <old app>/public/images/visitor --base <backup folder> --out cutover
```
It takes a few minutes and prints a table: for each old table, the rows read must equal imported + merged + archived +
rejected, or it stops and writes nothing. Reasons per row (ids only, no names): `cutover/import-report/rows.csv`.

Expected on the 2026-10-21 data: 3,269 visitors, 11,939 visits, 6,667 entries, 1,248 images. Rejected: 28 visits whose
visitor was deleted in the old system.

## 4. Load it on the new server
Copy `cutover` to the server, then `.\vms.ps1 restore <path>\cutover` and type `RESTORE`. It makes a `pre-restore`
backup first, which is the way back. Check: log in with the admin from the install, and with one old staff account (old
usernames and passwords still work); open Pengunjung and one visitor's photo; start a kiosk.

Then delete `old.sql`, the image copy, `cutover` and the step 2 copy from the office PC and the USB disk.

A newer dump can be imported later the same way (start again at step 2): rows already imported are updated, not
doubled.
