# Changelog

## 0.1.0 — unreleased
### Added
- Backend foundation (FastAPI + PostgreSQL 16, Alembic schema `0001`):
  - Staff login (argon2 + JWT) and kiosk device tokens.
  - Role permission matrix with a lockout guard, enforced server-side on every endpoint.
  - Append-only audit log (the DB role cannot update or delete it); viewing a full ID number is audited.
  - Masters (deactivate, never delete), kiosk options, company autocomplete with name normalisation.
  - Visitors: masked ID numbers, search, edit.
  - Kiosk registration that returns only the ticket.
  - Desk workflow: approve, reject with reason, approve & check-in, check-in/out with re-entry and overnight
    check-out. One open entry per visit is enforced by the database.
  - `/api/version` and a startup guard that refuses to run on an outdated schema.
- Dev Postgres compose file (`deploy/compose.dev.yml`).
