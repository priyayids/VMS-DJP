# Update: visitor_code lookup (Windows native server)

One update to the building-floor VMS lookup: look up the visitor by the 4-digit zero-padded `visitor_code`
(typed digits padded to 4, exact match) instead of `visitor_numbadge` with the `VST-` prefix. No database
migration, no new dependency and no `.env` change: `VMS_BUILDING_BADGE_PREFIX` / `badge_prefix` stays as the
display text shown on the kiosk.

## What is in this folder

| Path | What |
|---|---|
| `build.sh` | Builds `artifact/` on the build machine: compiled Python 3.12 backend, web app, manifest and checksums |
| `artifact/backend/` | API code as `.pyc` (no source), `migrations/`, `alembic.ini` |
| `artifact/web/` | Built kiosk + admin UI |
| `artifact/manifest.txt` | Version, commit, expected schema revision (`0017`) |
| `artifact/SHA256SUMS` | Checksums verified by the apply script |
| `apply-update.ps1` | The update script run on the server (Administrator) |
| `apply-update.cmd` | Double-click launcher that asks for Administrator rights |

## Apply on the server (staging)

1. Copy this whole folder to the server, e.g. `D:\djp-vms-update-visitor-code\`.
2. Double-click **`apply-update.cmd`** (or run `.\apply-update.ps1` in an Administrator PowerShell).
3. It checks the artifact checksums and that the live API schema revision is `0017`. If not, it stops without
   changing anything and tells you to use the full offline install upgrade.
4. It stops only `djp-vms-web` and `djp-vms-api` (database stays up), copies `backend\` and `web\` to
   `C:\Program Files\DJP VMS\update-backups\<stamp>-visitor-code\` as a rollback copy, replaces only `backend\`
   and `web\`, then starts the API and web and checks `/api/version`.
5. If the API does not come back, it puts the previous `backend\` and `web\` back and starts them again.

It does **not** run `install`, `vms.ps1`, `alembic`, or any database migration, and it does not touch `.env`,
data, database, kiosk tokens, building settings, logs, reports, `runtime\`, `Caddyfile` or the Windows services.

## Verify after applying

```powershell
cd 'C:\Program Files\DJP VMS'
.\vms.ps1 status
.\vms.ps1 check-building
```
- `status` shows the API answering and unchanged schema `0017`.
- `check-building` lists **Visitor codes today** (4-digit codes such as `0001`), and the prefix line says
  `card prefix='VST-'`.
- On a kiosk: Kartu Visitor gedung still shows `VST-` before the input; type the 4 digits (zeros optional) and
  confirm the name.

## Rollback

The script prints the backup location, e.g. `C:\Program Files\DJP VMS\update-backups\20261228-101500-visitor-code`.
In an Administrator PowerShell:

```powershell
Stop-Service djp-vms-web, djp-vms-api -Force
Remove-Item 'C:\Program Files\DJP VMS\backend', 'C:\Program Files\DJP VMS\web' -Recurse -Force
Copy-Item '<backup>\backend' 'C:\Program Files\DJP VMS\backend' -Recurse
Copy-Item '<backup>\web' 'C:\Program Files\DJP VMS\web' -Recurse
Start-Service djp-vms-api; Start-Service djp-vms-web
```

## Rebuild the artifact

On a Linux build machine (Python 3.12 via `uv`, Node, rsync):

```bash
deploy/update-visitor-code/build.sh
```

It writes fresh `artifact/backend/`, `artifact/web/`, `artifact/manifest.txt` and `artifact/SHA256SUMS`.
