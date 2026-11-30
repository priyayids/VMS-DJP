# Kartu Visitor: reading the building-floor VMS

Visitors who registered at the building lobby get a visitor badge (e.g. `T-11`). At the DJP kiosk they choose
**Kartu Visitor gedung**, type the number, confirm the name, and continue to the usual form. The data comes from the
building's database; our own data wins when we already know the ID number.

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
  `/building-media` folder, the `T-` prefix). A new or lost `VMS_SETTINGS_KEY` makes the stored secrets unreadable:
  the page says so and asks for them again. Other API workers pick a save up within 10 seconds.
- **`.env`**: once `VMS_BUILDING_DB_URL` (or `VMS_BUILDING_DB_HOST`) is set, every `VMS_BUILDING_*` value comes from
  `.env` and the page only shows them. Production: `.\vms.ps1 building-setup` asks for each value, writes `.env` and
  tests the connection; `.\vms.ps1 check-building` (or `vms-admin check-building`) tests again and lists the
  area/instansi codes, badge numbers and checkout values seen today, which is how to choose the values below
  (`deploy/OFFLINE.md` §5).

With no database host in either place the kiosk does not offer Kartu Visitor.

| Variable | Example | Meaning |
|---|---|---|
| `VMS_BUILDING_DB_URL` | `mysql+pymysql://vms_ro:<password>@10.0.0.20:3306/vms_kpdjpnew?charset=latin1` | MariaDB/MySQL over TCP, port 3306 |
| `VMS_BUILDING_AREA_ID` | `1` | `visitor_areaID` of the DJP building section; empty: not filtered |
| `VMS_BUILDING_INSTANSI_ID` | `1` | `visitor_instancID` of DJP; empty: not filtered |
| `VMS_BUILDING_BADGE_PREFIX` | `T-` | printed before the number; the visitor types only the digits |
| `VMS_BUILDING_MEDIA_MODE` | `http` | how their stored image values become files: `http`, `file`, `inline` or `sftp` (below) |
| `VMS_BUILDING_MEDIA_URL` | `http://10.0.0.20` | http: the base URL their paths (`/media/webcam/<uuid>.jpeg`) are served under |
| `VMS_BUILDING_MEDIA_DIR` | `/building-media` | file: the folder holding their `media` folder. Production fixes it; set `BUILDING_SHARE` (the Windows folder mounted there) instead |
| `VMS_BUILDING_SFTP_HOST` / `_PORT` | (database host) / `22` | sftp: their server |
| `VMS_BUILDING_SFTP_USER` / `_PASSWORD` | `vms_ro` | sftp: a read-only account; with a key, the password is the key's passphrase |
| `VMS_BUILDING_SFTP_KEY_PATH` | `/building-keys/building_sftp_key` | sftp: OpenSSH private key; empty: password login. `building-setup` copies the key there |
| `VMS_BUILDING_SFTP_DIR` | `/var/www/app` | sftp: the folder holding their `media` folder, on their server |
| `VMS_BUILDING_SFTP_HOST_KEY` | `SHA256:...` | sftp: pins their server's key; `check-building` shows the value. Empty: any key is accepted |

The VMS server must reach the building server on port 3306, and on the port of the image method (80/443 for http,
445 for a Windows share, 22 for sftp).

## Images
Their columns `visitor_imgktp` and `visitor_imgreal` hold paths like `/media/webcam/<uuid>.jpeg`. Which way the files
can be read is only known on site, so there are four methods and `check-building` tries every one that has its
settings, on one of today's values, and says which works:

| Method | Reads | Works when |
|---|---|---|
| `http` | `MEDIA_URL` + path | their web server serves `/media/...`: open one image URL in a browser on the LAN |
| `file` | the share folder + path | their media folder is shared (read only) and reachable from our server |
| `inline` | the value itself | the column holds the image as base64 or a `data:` URL instead of a path |
| `sftp` | `SFTP_DIR` + path over SSH | there is an SSH account on their server |

Only a plain relative path is accepted (letters, digits, `_ / . -`, no `..`), so a value in their database cannot
point us at another host or outside their media folder. Images over 3 MB are skipped. When the method gets nothing,
the kiosk photographs the card instead. Ask the vendor to allow the files to our server's IP only: they are ID cards
and faces.

`building-setup` asks only the chosen method's values. To compare methods, run it once per method (the values stay)
and set the one that works last; `check-building` then marks it "(in use)".

## The lookup
`sets_transvisitor` holds one row per visit, and badges are reused after checkout. So a badge number only matches:
- `visitor_numbadge` = prefix + typed number,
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

## Still to confirm with the vendor
Everything below is a guess in the mock (`deploy/dev/building-db/init/02-seed.sql`, marked `mock:`):
- the real badge prefix and whether the number sits in `visitor_numbadge`; and whether numbers are zero-padded
  (`T-01`): the visitor's digits are looked up exactly as typed, so `01` finds `T-01` and `1` finds `T-1`;
- what `visitor_areaID` / `visitor_instancID` hold for DJP;
- what `visitor_checkOut` holds before checkout (one active and one checked-out row settle it);
- whether their web server serves `/media/...` over HTTP (open one image URL in a browser). If not, the options are
  a read-only file share or SFTP.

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
VMS_BUILDING_AREA_ID=1
VMS_BUILDING_MEDIA_URL=http://127.0.0.1:58080             # mock web server
VMS_BUILDING_MEDIA_DIR=<repo>/deploy/dev/building-db      # the mock's media folder itself
VMS_BUILDING_SFTP_HOST=127.0.0.1                          # mock SFTP: vms_ro / vms_ro, files at /media
VMS_BUILDING_SFTP_PORT=52222
VMS_BUILDING_SFTP_USER=vms_ro
VMS_BUILDING_SFTP_PASSWORD=vms_ro
```
Every mock row points at the two synthetic images in `deploy/dev/building-db/media/`. The mock has no base64 rows, so
`inline` is covered by `backend/tests/test_building_media.py` only.
Badges in section 1 today: T-1, T-2, T-3 (reused: returns Joko), T-4, T-5, T-7 (passport), T-8, T-11. T-6, T-9 and
T-12 must find nothing. The rows are dated on the first start: run `down -v` and `up` again to test another day.
`backend/tests/test_building_card.py` runs the filter checks against the mock when it is up.
Remove the mock when the real database is connected: `docker compose -f deploy/dev/building-db/compose.yml down -v`
and delete the folder.
