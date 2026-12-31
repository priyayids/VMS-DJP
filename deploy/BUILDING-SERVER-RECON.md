# Survey of the building VMS server (Kartu Visitor)

One visit to their server should bring back everything the VMS needs to read their visitors: where the
database lives, how to log in to it, which values mean "DJP", the badge format, and how to fetch the face and
ID card photos. `building-recon.sh` collects it into one `.txt` file. It changes nothing on their server.

## Progress (2026-12-11, updated 2026-12-21 on site), resume here

Their server: Ubuntu 25.04, `10.254.10.30`, WIB clock, ufw off on 2026-12-11; ufw rules for 3306 and 8022 added 2026-12-21 (check `ufw status`). All commands below run **on their server** as root
unless marked otherwise. `A=/mnt/8227c8f0-0d7f-47de-a0b7-1f2586d2ef02/vms_kpdjp` (their app folder).

| Item | Found | State |
|---|---|---|
| Database | MariaDB on the host, `0.0.0.0:3306`, `vms_kpdjpnew` | done |
| DB account | `vms_ro'@'%'`, `SELECT` on `vms_kpdjpnew` only; network login tested (796 rows) | done (narrow `%` to our server IP later: `RENAME USER`) |
| Their app | PHP/CodeIgniter in Docker `vms_kpdjp`, HTTPS 443 only; `$A` is its `/var/www/html` | known |
| Area | `visitor_areaID = 'A-0003'` (GEDUNG Bhakti), confirmed with the user | done |
| Instansi | units 58-74 (TIK, DIP, Lobby...), all DJP | leave empty |
| Visitor code | 4 digits zero-padded (`0016`); badge prefix `VST-` is display only; exact match on `visitor_code` | done |
| Checkout | zero date and `visitor_flag = 0` while inside | matches our query |
| Face image | `visitor_imgreal = dir_uploads/visitor/area_3/webcam/<NAME>-<hex>.png` (spaces, apostrophes) | code handles it |
| Card image | `visitor_imgktp` = file name only (`-47FLxwMXRJ.jpg`), file in `area_3/card/` | code adds the folder |
| SSH | port 8022, ED25519 `SHA256:Gf8mXd5poutV0BE8SewAJctYmEfEo8oTpQdpKj33ses` | known |
| Photo user | Linux `vms_ro`, nologin shell, read ACL on `$A/dir_uploads`, read-only SFTP | done 2026-12-21: `sftp>` works, `area_3/webcam` and `area_3/card` readable |
| HTTP images | `https://` and `http://` (with `Host: vms.local`) both 404 for real photo paths | ruled out 2026-12-21: use `sftp` |

### Still to do
1. **SFTP fix: done 2026-12-21.** The script was not on their server (the bundle goes to our Windows server; copy
   `deploy/building-fix-sftp.sh` across first). It was done by hand instead: backup to `sshd_config.bak-vms`, the
   same `Match User vms_ro` block appended with `printf` (a pasted heredoc hung at `>`), `sshd -t`, restart. Kept
   below for a reinstall. (Rehearsed 2026-12-19 on an Ubuntu 25.04 VM set up like theirs: the same error number before, files
   readable and writes refused after.) Login works, then fails with `Received message too long 1416128883` ("This" from nologin's
   "This account is currently not available"): their SSH runs SFTP through the user's shell. Give `vms_ro` the
   built-in read-only SFTP:
   ```bash
   sudo bash building-fix-sftp.sh          # in deploy/ of the bundle; keeps a backup, restores it if anything fails
   sftp -P 8022 vms_ro@127.0.0.1           # 'sftp>' must appear; type bye
   ```
   Ask their IT first (it restarts SSH on their production server) and keep a second session open.
   `sudo bash building-fix-sftp.sh --undo` puts their settings back.
   Photo password: a longer one was set by 2026-12-21 (on the handover sheet, not here).
2. **HTTP test: done 2026-12-21, every line 404, HTTP is out.** Kept for a recheck:
   ```bash
   curl -k -sI "https://10.254.10.30/dir_uploads/visitor/area_3/card/-47FLxwMXRJ.jpg" | head -5
   curl -sI "https://10.254.10.30/dir_uploads/visitor/area_3/card/-47FLxwMXRJ.jpg" | head -3; echo "exit=${PIPESTATUS[0]}"
   echo | openssl s_client -connect 10.254.10.30:443 2>/dev/null | openssl x509 -noout -subject -issuer -dates
   F=$(ls $A/dir_uploads/visitor/area_3/webcam | head -1); curl -k -s -o /dev/null -w "%{http_code} %{content_type}\n" "https://10.254.10.30/dir_uploads/visitor/area_3/webcam/${F// /%20}"
   curl -s -o /dev/null -w "%{http_code} %{content_type}\n" -H "Host: vms.local" "http://10.254.10.30/dir_uploads/visitor/area_3/card/-47FLxwMXRJ.jpg"
   ```
   | Result | Then |
   |---|---|
   | last line `200` | plain HTTP via aaPanel nginx; code change: send `Host: vms.local` |
   | line 1 `200`, line 2 `exit=60` | HTTPS with an untrusted certificate; no code change: import their certificate on our server (`Import-Certificate -CertStoreLocation Cert:\LocalMachine\Root`), then `http` with `https://10.254.10.30` (rehearsed). The certificate must name that IP; if not, use SFTP |
   | line 1 not `200` | HTTP is out, use SFTP |

   If line 1 is `200`, their ID card photos download without a login from anyone on the LAN: tell the vendor.
3. **Card or face folder?** The same file name is in `area_3/card/` and `area_3/face/`; the code uses `card`.
   Check which one is the whole card (about 1000x630, wide):
   ```bash
   file $A/dir_uploads/visitor/area_3/card/-47FLxwMXRJ.jpg $A/dir_uploads/visitor/area_3/face/-47FLxwMXRJ.jpg
   ```
4. **Optional, narrow the photo user to the DJP building** (it can read all five areas now):
   ```bash
   setfacl -R -x u:vms_ro $A/dir_uploads && setfacl -R -d -x u:vms_ro $A/dir_uploads
   setfacl -m u:vms_ro:x $A/dir_uploads $A/dir_uploads/visitor
   setfacl -R -m u:vms_ro:rX $A/dir_uploads/visitor/area_3 && setfacl -R -d -m u:vms_ro:rX $A/dir_uploads/visitor/area_3
   ```
5. **On our VMS server** (Windows Server 2022, PowerShell): `Test-NetConnection 10.254.10.30 -Port 3306` and
   `-Port 8022`, then `.\vms.ps1 building-setup`: host `10.254.10.30`, port 3306, `vms_kpdjpnew`, user `vms_ro`,
   area `A-0003`, instansi empty, prefix `VST-`, image method `sftp` (port 8022, folder `$A` written out). Both
   ports must pass the server's own firewall and any network firewall between the two subnets. Then `.\vms.ps1 check-building` until every line is OK, and pin the SFTP host key it shows.
6. **Acceptance:** a real lobby badge from today through the kiosk: a known NIK (our data, no fetch) and a new one
   (their data and both images).

The rest of this file is the original survey guide.

---

**Before you start:** get the building vendor's or IT's OK to run commands on their server. The script needs
`sudo` to read the web server and config files. It assumes their server runs **Linux**: if `uname` fails, it is
Windows and this script does not apply.

## 1. What we need, and where it goes on our side

| We need | Found in the txt under | Our setting (`building-setup` / Admin → Kartu Visitor) |
|---|---|---|
| Server IP, the DB port, whether MariaDB listens on the LAN | SYSTEM, LISTENING PORTS, MARIADB SERVER CONFIG (`bind-address`) | `VMS_BUILDING_DB_HOST`, `_PORT` |
| Database name | DATABASE (`SHOW DATABASES`) | `VMS_BUILDING_DB_NAME` (`vms_kpdjpnew` assumed) |
| A **SELECT-only** login for us | none: ask the vendor (step 4) | `VMS_BUILDING_DB_USER`, `_PASSWORD` |
| Charset | `@@character_set_database` | our URL uses `charset=latin1`; tell me if it is not latin1 |
| DB server time zone | `NOW()`, `@@system_time_zone` | must be WIB: we compare `visitor_date` with our "today" |
| Area ID of the DJP section | `sets_branch` + visits per area | `VMS_BUILDING_AREA_ID` |
| Instansi ID of DJP | `sets_instansi` + visits per instansi | `VMS_BUILDING_INSTANSI_ID` |
| Visitor code format (`0072`? 4-digit zero-padded) | `visitor_code` list (`check-building`) | lookup exact match; `VMS_BUILDING_BADGE_PREFIX` is display only |
| What "not checked out" looks like | `checkout_state` | our lookup assumes `zero date`; anything else = code change |
| Column names and types | `information_schema.COLUMNS` | checked against our query (`app/building/source.py`) |
| Image values: path or base64 | `imgreal` / `imgktp` | `VMS_BUILDING_MEDIA_MODE` |
| Image served over HTTP? | IMAGE TEST, `HTTP 200 image/jpeg` | `http` + `VMS_BUILDING_MEDIA_URL` |
| Image folder on disk | MEDIA FOLDERS, IMAGE TEST "file on disk" | `sftp` → `VMS_BUILDING_SFTP_DIR` (the folder that holds `media`) |
| SSH port and host key | SSH AND SFTP | `VMS_BUILDING_SFTP_PORT`, `_HOST_KEY` |
| Firewall rules | FIREWALL | whether our server IP must be opened on 3306 / 80 / 22 |
| Where their app runs | PROCESSES AND SERVICES, WEB SERVER | context only |

## 2. Run the script

1. Put `deploy/building-recon.sh` on their server (type it in `nano building-recon.sh`, or paste it).
2. Check for typos, then run it:
   ```bash
   bash -n building-recon.sh && echo OK      # syntax check, runs nothing
   sudo bash building-recon.sh
   ```
3. It asks for a **DB user and password**. Use any account that can read `vms_kpdjpnew` (their app's account
   from the APP DB CONFIG section, or the one in DBeaver). The password is not shown, not written to the file,
   and the queries only read. Press Enter at the user prompt to skip the database part.
4. If the database runs on another host or port, run it as
   `sudo DB_HOST=10.x.x.x DB_PORT=3306 bash building-recon.sh`.
5. It ends with `Saved: <path>.txt`. Look through the file before taking it: passwords are masked, and it holds
   no visitor names, ID numbers or photos (only counts, badge numbers, codes and image file names).

**The real passwords are masked in the file on purpose.** Read the one you need on screen
(`sudo cat <config file>`) and write it on the handover sheet, not in the txt.

Run it **during office hours**: the "today" queries and the image test need visitors registered today.

## 3. The same queries in DBeaver (if there is no `mysql` client on the server)

- Connection details: right-click their connection → **Edit Connection**: host, port, database, user. Note the
  user name; ask the vendor for the password if it is not saved. DBeaver keeps saved passwords encrypted, do not
  try to extract them.
- Open an SQL editor on `vms_kpdjpnew`, paste everything between `<<'SQL'` and `SQL` from the script, and run it
  as a script (**Alt+X**). Each query opens its own result tab. Copy each tab
  (right-click → **Advanced Copy** → with headers) into one `.txt` file.
- The `mysql.user` query fails for a normal account: that is fine.
- The image test: copy one `imgreal` value (e.g. `/media/webcam/<uuid>.jpeg`) and open
  `http://<their server IP>/media/webcam/<uuid>.jpeg` in a browser on their LAN. Image shown = `http` works.
  Do not save the image.

## 4. Ask the vendor for our own read-only account

Do not use their app's account in our VMS: it can write, and a password change on their side breaks us. Ask
them to run this on the building database (they choose the password; the IP is our VMS server):
```sql
CREATE USER 'vms_ro'@'<our VMS server IP>' IDENTIFIED BY '<password>';
GRANT SELECT ON vms_kpdjpnew.* TO 'vms_ro'@'<our VMS server IP>';
```
And, depending on the txt:
- `bind-address = 127.0.0.1` or `skip-networking`: MariaDB does not listen on the LAN. They must open it to our
  IP on 3306, or we cannot connect at all.
- Firewall (`ufw` / `firewall-cmd` / `iptables`): allow our server IP on 3306, plus 80/443 for `http` images or
  22 for `sftp`.
- No HTTP for `/media`: a read-only SSH account (`sftp`) limited to the media folder.

## 5. Bring back

- [ ] The `building-recon-*.txt` file
- [ ] The vendor's answer for the `vms_ro` account (user name; password on the handover sheet)
- [ ] Which area and instansi is DJP, confirmed by someone at the lobby desk
- [ ] One badge number in use right now, with the visitor still inside (to test the lookup end to end)

## 6. Then, on our VMS server

`.\vms.ps1 building-setup` with the values from step 1, area and instansi empty first, then
`.\vms.ps1 check-building` until every line is OK (`SERVER-2022-CHECKLIST.md` C5). If the txt shows a column
missing or renamed, `checkout_state` other than `zero date`, or a charset other than latin1, send me the txt
before go-live: our query needs a change.
