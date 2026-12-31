# Kartu Visitor: reading the building-floor VMS

Visitors who registered at the building lobby get a visitor badge (e.g. `VST-0016`) with a 4-digit zero-padded
visitor code (`0016`) in the building database. At the DJP kiosk they choose **Kartu Visitor gedung**, type the
digits, confirm the name, and continue to the usual form. The data comes from the building's database; our own data
wins when we already know the ID number.

## Read only
The VMS never writes to the building database:
1. **The account** must have `SELECT` only on `vms_kpdjpnew`. This is the real guarantee: ask the building vendor
   for it (`GRANT SELECT ON vms_kpdjpnew.* TO 'vms_ro'@'<VMS server IP>'`).
2. Every session is opened `READ ONLY`, so even a wrongly granted account cannot write.
3. `backend/app/building/source.py` holds every query (the lookup, and the read-only connection test).

## Settings
Two places, and `.env` wins:
- **Admin page** (Pengguna & Role → Kartu Visitor, permission `user.manage`): for setting up and testing on site.
  Used while `.env` sets no building database. Saved in our database (`building_setting`); the database password,
  SFTP password and SFTP key are encrypted with `VMS_SETTINGS_KEY` (install adds it to `.env`) and never sent back to
  the browser. Every save is in the activity log (field names, never secret values). **Tes koneksi** runs the same
  checks as `check-building` on the saved settings. A field left empty keeps the `.env` value (production's
  `/building-media` folder, the `VST-` display prefix). A new or lost `VMS_SETTINGS_KEY` makes the stored secrets unreadable:
  the page says so and asks for them again. Other API workers pick a save up within 10 seconds.
- **`.env`**: once `VMS_BUILDING_DB_URL` (or `VMS_BUILDING_DB_HOST`) is set, every `VMS_BUILDING_*` value comes from
  `.env` and the page only shows them. Production: `.\vms.ps1 building-setup` asks for each value, writes `.env` and
  tests the connection; `.\vms.ps1 check-building` (or `vms-admin check-building`) tests again and lists the
  area/instansi codes, visitor codes and checkout values seen today, which is how to choose the values below
  (`deploy/OFFLINE.md` §5). When it passes, `vms.ps1` also saves their table layout (`vms-admin building-layout`: tables
  and columns, no rows) to `reports\building-layout-<date>.tsv`.

With no database host in either place the kiosk does not offer Kartu Visitor.

| Variable | Example | Meaning |
|---|---|---|
| `VMS_BUILDING_DB_URL` | `mysql+pymysql://vms_ro:<password>@10.254.10.30:3306/vms_kpdjpnew?charset=latin1` | MariaDB/MySQL over TCP, port 3306 |
| `VMS_BUILDING_AREA_ID` | `A-0003` | `visitor_areaID` of the DJP building section: their `sets_branch.branch_code`, not `branch_ID`; empty: not filtered |
| `VMS_BUILDING_INSTANSI_ID` | (empty) | `visitor_instancID` (`sets_instansi.instansID`, e.g. `61`); every instansi in A-0003 is a DJP unit, so leave it empty unless the kiosk serves one unit only |
| `VMS_BUILDING_BADGE_PREFIX` | `VST-` | displayed before the typed digits (`VST-0016`) on the kiosk only; not part of the lookup |
| `VMS_BUILDING_MEDIA_MODE` | `sftp` | how their stored image values become files: `http`, `file`, `inline` or `sftp` (below) |
| `VMS_BUILDING_MEDIA_URL` | `http://10.0.0.20` | http: the base URL their paths (`dir_uploads/visitor/...`) are served under |
| `VMS_BUILDING_MEDIA_DIR` | `/building-media` | file: their app folder (the one holding `dir_uploads`). Production fixes it; set `BUILDING_SHARE` (the Windows folder mounted there) instead |
| `VMS_BUILDING_SFTP_HOST` / `_PORT` | (database host) / `8022` | sftp: their server (SSH listens on 8022 on site) |
| `VMS_BUILDING_SFTP_USER` / `_PASSWORD` | `vms_ro` | sftp: a read-only account; with a key, the password is the key's passphrase |
| `VMS_BUILDING_SFTP_KEY_PATH` | `/building-keys/building_sftp_key` | sftp: OpenSSH private key; empty: password login. `building-setup` copies the key there |
| `VMS_BUILDING_SFTP_DIR` | `/mnt/8227c8f0-0d7f-47de-a0b7-1f2586d2ef02/vms_kpdjp` | sftp: their app folder (holding `dir_uploads`), on their server |
| `VMS_BUILDING_SFTP_HOST_KEY` | `SHA256:...` | sftp: pins their server's key; `check-building` shows the value. Empty: any key is accepted |

The VMS server must reach the building server on port 3306, and on the port of the image method (80/443 for http,
445 for a Windows share, 22 for sftp).

## Images
`visitor_imgreal` (the face) holds a path relative to their app folder, with the visitor's
name in the file name: `dir_uploads/visitor/area_3/webcam/LUIS STEVEN-6b1ba622b2ef7.png`. `visitor_imgktp` holds only
the file name (`-47FLxwMXRJ.jpg`); the file is in the `card` folder beside the face photo's folder
(`dir_uploads/visitor/area_3/card/`), and `card_path()` in `source.py` adds that folder. Which way the files
can be read is only known on site, so there are four methods and `check-building` tries every one that has its
settings, on one of today's values, and says which works:

| Method | Reads | Works when |
|---|---|---|
| `http` | `MEDIA_URL` + path | their web server serves `dir_uploads/...`: open one image URL in a browser on the LAN |
| `file` | the share folder + path | their media folder is shared (read only) and reachable from our server |
| `inline` | the value itself | the column holds the image as base64 or a `data:` URL instead of a path |
| `sftp` | `SFTP_DIR` + path over SSH | there is an SSH account on their server |

Only a plain relative path is accepted (letters, digits, space and `_ / . , ' ( ) -`, no `..`), so a value in their database cannot
point us at another host or outside their media folder. Images over 3 MB are skipped. When the method gets nothing,
the kiosk photographs the card instead. Ask the vendor to allow the files to our server's IP only: they are ID cards
and faces.

`building-setup` asks only the chosen method's values. To compare methods, run it once per method (the values stay)
and set the one that works last; `check-building` then marks it "(in use)".

## The lookup
`sets_transvisitor` holds one row per visit. So the typed digits only match:
- `visitor_code` = the typed digits padded to 4 (`16` and `0016` both match `0016`), exact match; the badge prefix
  shown on the kiosk is display only,
- `visitor_date` = today on the VMS server (WIB),
- `visitor_checkOut` = `0000-00-00 00:00:00` (not checked out yet),
- the area and instansi above, when set,
- the newest such row.

Their `visitor_identitynumber` then finds the visitor in our data. Known (with a card image on file): our data, no
new image. New: their name, phone, company and images. Their table has no identity type: a number we already hold
keeps its type, otherwise its shape decides (16 digits NIK, 18 NIP, 14-15 SIM, a letter then 5-8 letters/digits
passport, the rest "Lainnya"). The confirmation shows the name the lobby registered; the form uses ours when known.
Every badge lookup, found or not, is rate limited per kiosk (30 a minute, 200 a day) and recorded in the activity
log.

## Seen on their server (2026-12-11)
Survey: `deploy/BUILDING-SERVER-RECON.md`. Their server is Ubuntu 25.04 at `10.254.10.30` (WIB clock):
- MariaDB on the host, listening on `0.0.0.0:3306`, database `vms_kpdjpnew`; no host firewall (ufw inactive).
- Their app: PHP 7.4/CodeIgniter in the Docker container `vms_kpdjp`, HTTPS on 443 only. Its folder
  `/mnt/8227c8f0-0d7f-47de-a0b7-1f2586d2ef02/vms_kpdjp` is mounted as `/var/www/html`; photos under
  `dir_uploads/visitor/area_<n>/{webcam,card,face,scan,...}`.
- SSH on port 8022.
- `visitor_areaID` = `A-0003` (GEDUNG Bhakti); `visitor_instancID` = units like `60` TIK (Data Center), `61`
  Monitoring TIK; badges `VST-0016`; `visitor_checkOut` = zero date and `visitor_flag` = 0 while inside.

Still open:
- a `vms_ro` SELECT-only account for our server's IP, and an SFTP account (read only) on port 8022;
- `visitor_flag` after checkout.
- `http` would go to their container's HTTPS with a certificate our server does not trust: use `sftp`.

## Testing locally
The mock (MariaDB, synthetic data, SELECT-only user `vms_ro`) lives in `deploy/dev/building-db/`, separate from our
database:
```bash
docker compose -f deploy/dev/building-db/compose.yml up -d --wait     # 127.0.0.1:53306
# backend/.env: the database, and all four image methods pointed at the mock
VMS_BUILDING_DB_HOST=127.0.0.1
VMS_BUILDING_DB_PORT=53306
VMS_BUILDING_DB_USER=vms_ro
VMS_BUILDING_DB_PASSWORD=vms_ro
VMS_BUILDING_AREA_ID=A-0003
VMS_BUILDING_MEDIA_URL=http://127.0.0.1:58080             # mock web server
VMS_BUILDING_MEDIA_DIR=<repo>/deploy/dev/building-db/media  # the mock's stand-in for their app folder
VMS_BUILDING_SFTP_HOST=127.0.0.1                          # mock SFTP: vms_ro / vms_ro, their app folder at /app
VMS_BUILDING_SFTP_DIR=/app
VMS_BUILDING_SFTP_PORT=52222
VMS_BUILDING_SFTP_USER=vms_ro
VMS_BUILDING_SFTP_PASSWORD=vms_ro
```
Every mock row points at the two synthetic images in `deploy/dev/building-db/media/`. The mock has no base64 rows, so
`inline` is covered by `backend/tests/test_building_media.py` only.
Visitor codes in section A-0003 today (type the digits, zeros optional): 0001 (Budi), 0002 (Siti), 0003 (Agus),
0004 (Dewi), 0005 (John Doe, passport), 0006 (Rina), 0007 (Hendra), 0009 (Joko; badge VST-0003 reused after Eko's
0008 checked out). 0008, 0010 (checked out), 0011 (yesterday) and 0013/0014 (other building) must find nothing. The
rows are dated on the first start: run `down -v` and `up` again to test another day.
`backend/tests/test_building_card.py` runs the filter checks against the mock when it is up.
Remove the mock when the real database is connected: `docker compose -f deploy/dev/building-db/compose.yml down -v`
and delete the folder.
