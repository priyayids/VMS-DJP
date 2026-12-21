# Operations: maintenance and security reports

After go-live the VMS keeps the raw data for two monthly reports and writes each one as an Excel file on request:
- **Laporan pemeliharaan** (preventive and corrective maintenance): availability, outages, backups, disk and database
  size, kiosks, and every server error.
- **Laporan keamanan** (security): logins, failed logins, sensitive actions, accounts, kiosk tokens and API keys.

Both files only read data. Fill the empty columns (cause, action, resolution), add your narrative, and send them.

## Making a report (production server)
In PowerShell, in `C:\Program Files\DJP VMS`:
```powershell
.\vms.ps1 report 2026-11            # reports\laporan-pemeliharaan-2026-11.xlsx
.\vms.ps1 security-report 2026-11   # reports\laporan-keamanan-2026-11.xlsx
```
Or double-click `tools.cmd` and pick 6 or 7. Without a month, both take last month. The `reports\` folder gets the same access limits as the backups:
the files hold usernames, IP addresses and visitor counts.

Elsewhere (dev): `vms-admin maintenance-report --month 2026-11 --out file.xlsx`, and
`vms-admin security-report` with the same options.

## Where the data comes from
| Data | Where | Kept |
|---|---|---|
| Health check: app version, schema revision, database size, free disk on the media volume, kiosks seen in the last hour | table `health_check`, one row per hour, written by the API | 12 months (`VMS_OPS_RETENTION_DAYS`, default 365) |
| Server errors (HTTP 5xx): time, request ID, method, path without query string, error type, first line of the message | table `server_error`, written when the error happens | 12 months |
| Logins, failed logins, exports, ID views, account, key and token changes | table `audit_event` (Log Aktivitas) | not purged; the table refuses edits and deletes |
| Backups | folder names and sizes in `VMS_BACKUP_DIR`, read by the API | as `BACKUP_KEEP` (12 monthly) and `BACKUP_KEEP_DAILY` (14 daily) |
| Request log: one JSON line per request (time, request ID, method, path, status, duration, IP) and full tracebacks | service log: `.\vms.ps1 logs api` (`logs\djp-vms-api.*.log`) | rolled at 10 MB x 10 files: short-term troubleshooting only |

The query string never reaches a log or a table: kiosk and admin searches carry names and ID numbers. A server error
stores only the first line of the message, because database errors carry the query values on later lines.

**Availability.** The API writes a health check once per hour while it is up. In the report, an hour without a check
counts as an hour the service was unavailable. Monitoring starts at the first health check ever recorded, so the
month of installation is not counted as downtime. If the server itself is off, the hours are missing too; the cause
column on the *Gangguan layanan* sheet is where you say whether that was planned.

**Request ID.** Every response carries `X-Request-ID`. A row on *Pemeliharaan korektif* has the same ID as the JSON
lines in `.\vms.ps1 logs api`, so you can find the traceback for an error (while the service log still holds it).

## Laporan pemeliharaan: sheets
| Sheet | Content | You fill in |
|---|---|---|
| Ringkasan | period, version, schema revision, availability %, hours monitored and down, 5xx count, backups, database size at start and end, lowest free disk, kiosks, visits and check-ins | |
| Gangguan layanan | each run of missing health checks: from, until, hours | cause, action |
| Pemeriksaan harian | per day: checks (of 24), database size, lowest free disk, most kiosks active | |
| Backup | backups made in the month: folder, time, size | |
| Kiosk | each kiosk: active, last connection | |
| Pemeliharaan korektif | each server error | cause, action, resolution status |

## Laporan keamanan: sheets
| Sheet | Content |
|---|---|
| Ringkasan | counts: logins, failed logins, distinct usernames and IPs on failed logins, exports, full ID views, ID image views, deletions, account and role changes, key and token changes, kiosk lookups |
| Login gagal | failed logins grouped by username and IP: count, first, last (most first) |
| Aktivitas sensitif | every export, deletion, full ID number view, ID image view, account or role change, and kiosk token or API key change, with the Log Aktivitas sentence |
| Akun pengguna | every account: role, active, last login, last password change, failed logins in the month |
| Kiosk dan API key | every kiosk token and API key: active, allowed IPs, last connection, created |

## Not covered yet
- TLS certificate expiry: Caddy renews the local CA certificates itself; a public certificate is not in use yet.
- Rate-limit hits (HTTP 429) are not stored; repeated failed logins show on *Login gagal*.
- The kiosk PCs (scanner agent, browser) report nothing to the server beyond their last connection.
