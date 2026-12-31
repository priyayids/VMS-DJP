# Reset a staging admin's username and password

Recovery for the Windows native server (same install as `deploy/server-windows/`) when the only super admin's
username and/or password is forgotten. It resets **one active `SUPER_ADMIN` account** and leaves roles, other
accounts, `.env`, services and data untouched.

## Run on the staging server

1. Copy this whole folder to the server, e.g. `D:\reset-admin\`.
2. Right-click **`reset-admin.cmd` → Run as administrator** (or run `.\reset-admin.ps1` from an Administrator
   PowerShell in that folder).
3. Pick the account from the list of active super admins. Enter the new username (Enter keeps the shown one) and
   the new password twice (10–200 characters, masked).
4. Type `RESET` to confirm.

It uses the installed `C:\Program Files\DJP VMS\runtime` Python and compiled backend, connecting with the
runtime database user from `C:\Program Files\DJP VMS\.env`. It does not need the API to be stopped and does not
need a backend update. The password is hashed with the app's own `hash_password`, never printed or saved; the
account's existing sessions are signed out, and an audit event is added.

## Verify

Log in at `https://<server address>/admin` with the new username and password.

If the script says no active `SUPER_ADMIN` was found, it changed nothing: check whether the admin account was
deleted/inactivated before using this recovery tool.
