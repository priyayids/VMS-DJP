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
Production: `.\vms.ps1 building-setup` asks for each value, writes `.env` and tests the connection; `.\vms.ps1
check-building` (or `vms-admin check-building`) tests again and lists the area/instansi codes, badge numbers and
checkout values seen today, which is how to choose the values below (`deploy/OFFLINE.md` §5). Dev: `backend/.env`,
then restart the API. With no URL the kiosk does not offer Kartu Visitor.

| Variable | Example | Meaning |
|---|---|---|
| `VMS_BUILDING_DB_URL` | `mysql+pymysql://vms_ro:<password>@10.0.0.20:3306/vms_kpdjpnew?charset=latin1` | MariaDB/MySQL over TCP, port 3306 |
| `VMS_BUILDING_AREA_ID` | `1` | `visitor_areaID` of the DJP building section; empty: not filtered |
| `VMS_BUILDING_INSTANSI_ID` | `1` | `visitor_instancID` of DJP; empty: not filtered |
| `VMS_BUILDING_BADGE_PREFIX` | `T-` | printed before the number; the visitor types only the digits |
| `VMS_BUILDING_MEDIA_URL` | `http://10.0.0.20` | where their image paths (`/media/webcam/<uuid>.jpeg`) are served; empty: the kiosk photographs the card |

The VMS server must reach the building server on port 3306 (and on the media URL's port).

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
# backend/.env
VMS_BUILDING_DB_URL=mysql+pymysql://vms_ro:vms_ro@127.0.0.1:53306/vms_kpdjpnew?charset=latin1
VMS_BUILDING_AREA_ID=1
```
Badges in section 1 today: T-1, T-2, T-3 (reused: returns Joko), T-4, T-5, T-7 (passport), T-8, T-11. T-6, T-9 and
T-12 must find nothing. The rows are dated on the first start: run `down -v` and `up` again to test another day.
`backend/tests/test_building_card.py` runs the filter checks against the mock when it is up.
Remove the mock when the real database is connected: `docker compose -f deploy/dev/building-db/compose.yml down -v`
and delete the folder.
