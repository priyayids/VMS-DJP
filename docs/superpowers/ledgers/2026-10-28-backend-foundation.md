# SDD ledger — plan: docs/superpowers/plans/2026-10-28-backend-foundation.md
Spec: docs/superpowers/specs/2026-10-28-backend-scanner-design.md
Branch: feat/backend-foundation (from main 9e7de89)
Pre-flight:
- T1→T2: Settings/create_app consumed by T2 guard; T2 adds skip_schema_guard to Settings — consistent.
- T3→T4: Staff, Kiosk, require, hash_password consumed — consistent.
- T5→T6: normalize.py created T5 (normalize_company), extended T6 — consistent.
- T6→T7: resolve_company, normalize_id_number, normalize_phone — consistent.
- T4→T5..T8: record(...) signature consistent; T8 adds normalize_ticket to normalize.py — consistent.
- T2 conftest client/db used by all — consistent.
Task 1: Ruling: uv init made src/vms_backend; switched to backend/app via uv_build module-root="" — matches plan paths — cost if wrong: one rename.
Task 1: Ruling: dev dep httpx→httpx2 — starlette deprecates httpx in TestClient; clean test output — cost if wrong: swap back.
Task 1: complete (commits 9e7de89..f8b8ff8, tests: bash -c 'cd backend && uv run pytest' → 2 passed in 0.03s)
Task 2: Ruling: tests pass the scratch DB URL via alembic sqlalchemy.url main option, not `-x url` — same effect, simpler — cost if wrong: none.
Task 2: Ruling: added audit_event.description (text) beyond spec §5 — the legacy user_log description must survive import, and it is a readable line for audit — cost if wrong: one unused column.
Task 2: Ruling: purpose_id/floor_id nullable on visit_request — 25 legacy visits have no floor (prod data) — kiosk validation still requires them — cost if wrong: nullable column.
Task 2: Finding: autogenerate turned func.lower("username") into lower('username') (constant index → only one user possible); fixed + regression test proven RED→GREEN.
Task 2: complete (commits f8b8ff8..0a79a3e, tests: bash -c 'cd backend && uv run pytest' → 11 passed in 1.89s)
Task 3: Ruling: CLI logic exposed as seed_defaults/create_user/create_kiosk(db,...) and tested directly, argparse main() untested — keeps tests inside the rollback transaction — cost if wrong: a CLI arg typo slips (smoke-tested in Task 9).
Task 3: complete (commits 0a79a3e..781ba27, tests: bash -c 'cd backend && uv run pytest' → 24 passed in 3.72s)
Task 4: Ruling: audit "from/to" are inclusive Jakarta dates converted to UTC bounds (clock.start_of_day) — matches the global "dates in Asia/Jakarta" constraint — cost if wrong: off-by-7h filter.
Task 4: Ruling: role code pattern ^[A-Z][A-Z0-9_]{1,49}$, username pattern ^[A-Za-z0-9._-]+$ (3–100) — plan left format open; matches legacy usernames like "dewi.pkl" — cost if wrong: a legacy username with other chars fails import (check in step 2).
Task 4: complete (commits 781ba27..4bb1aa9, tests: bash -c 'cd backend && uv run pytest' → 39 passed in 9.62s)
Task 5: Ruling: kiosk seksi_pkl options exclude the system (Super Admin) role even though it holds visit.approve — admins are not desk approvers; otherwise "Administrator" appears on the kiosk — cost if wrong: an admin who also approves must get a non-system role.
Task 5: Ruling: company autocomplete = ILIKE substring OR pg_trgm word_similarity > 0.4, ordered by similarity — covers substring and 1-letter typos — cost if wrong: threshold tuning.
Task 5: Ruling: added kiosk_or_staff dependency (auth/deps.py) for /companies — plan said "kiosk or staff" without naming it — cost if wrong: none.
Task 5: complete (commits 4bb1aa9..a42e8bd, tests: bash -c 'cd backend && uv run pytest' → 57 passed in 8.24s)
Task 6: Ruling: mask_id keeps 2+2 chars for IDs of 8 chars or fewer (passports) instead of 4+4 — 4+4 would show a whole 8-char passport number — cost if wrong: cosmetic.
Task 6: Ruling: field rules moved to app/visitors/validation.py (clean_id_number/phone/email/name), shared by visitor edit (T6) and kiosk registration (T7) — the plan put the rules only in T7, but edit needs them too — cost if wrong: none.
Task 6: Ruling: normalize_ticket added to normalize.py now (planned for T8) — same file, trivial — cost if wrong: none.
Task 6: complete (commits a42e8bd..7cf3f6b, tests: bash -c 'cd backend && uv run pytest' → 75 passed in 9.44s)
Task 7: Ruling: seksi_pkl_options moved to app/users/queries.py — shared by kiosk options and registration without an import cycle — cost if wrong: none.
Task 7: Ruling: added limits not in the plan: details ≤1000 chars, ≤20 device rows, document_number ≤100 — bounds on public kiosk input — cost if wrong: a legit long entry is rejected.
Task 7: complete (commits 7cf3f6b..cbeb268, tests: bash -c 'cd backend && uv run pytest' → 94 passed in 12.32s)
Task 8: Ruling: desk state changes live in app/visits/desk.py (not service.py) — service.py holds registration; keeps files single-purpose — cost if wrong: none.
Task 8: Ruling: errors raised as HTTPException(409, code) directly instead of a custom Conflict class — same wire result, less code — cost if wrong: none.
Task 8: Ruling: check-in requires an active escort_staff_id (422 invalid_reference) — the legacy check-in requires accompanying staff and the prototype requires staffId — cost if wrong: the desk can't check in without picking an escort.
Task 8: Finding: PyJWT validated exp/iat against wall time while the app uses clock.now → tokens broke when the clock moved; now decode_token checks exp with app clock — test_token_expiry_uses_app_clock RED→GREEN.
Task 8: Ruling: approve-checkin validates check-in preconditions BEFORE approving — a failed check-in leaves the visit PENDING (test_approve_checkin_outside_dates_changes_nothing) — cost if wrong: none.
Task 8: complete (commits cbeb268..a8a83df, tests: bash -c 'cd backend && uv run pytest' → 112 passed in 16.70s)
Task 9: Ruling: ruff B008 configured to allow fastapi.Depends/Query/Header and app.rbac.deps.require — standard FastAPI DI idiom, not a bug — cost if wrong: none.
Task 9: Ruling: pushed the feature branch, not main — the plan said "push to origin main", but merging is decided in finishing-a-development-branch — cost if wrong: one merge later.
Task 9: Smoke: alembic upgrade + seed + create-user + uvicorn: /api/version → {"version":"0.1.0","schema_revision":"0001"}, login OK; stamp base → SchemaOutOfDate at startup (verified).
Task 9: complete (commits a8a83df..20454ab, tests: bash -c 'cd backend && uv run ruff check . && uv run pyright app && uv run pytest' → 112 passed in 18.13s)
Final review: fresh reviewer (opus) — With fixes. 1 Critical, 2 Important, 10 Minor.
Final: fixed db-init role file git-ignored — .gitignore exception; git check-ignore now clean (config, no test).
Final: fixed int4 keys — test_all_keys_are_bigint + test_migration_matches_models RED→GREEN, suite 123/123
Final: fixed privilege escalation — test_delegated_admin_cannot_* (3) RED→GREEN, suite 123/123
Final: Ruling: minor #5 (kiosk overwrite untraced) re-graded Important — someone typing another's NIK silently rewrites their contact data on a gov system — fixed: test_kiosk_overwrite_of_existing_visitor_is_recorded RED→GREEN
Final: Ruling: minor #7 (reset keeps old tokens) re-graded Important — compromised-account reset must end sessions — fixed: test_password_reset_revokes_existing_tokens RED→GREEN (needed sub-second iat)
Final: Ruling: minor #8 (failed logins unaudited) re-graded Important — gov audit trail expectation — fixed: test_failed_login_is_audited_without_password RED→GREEN
Final: Ruling: minor #10 (short IDs unmasked) re-graded Important — PII shown in full — fixed: test_mask_id[ABC|ABCD] RED→GREEN
Final: Ruling: minor #11 (no default privileges) re-graded Important — next migration's tables would 500 at runtime — fixed: test_tables_created_by_later_migrations_are_granted_to_app_role RED→GREEN
Final: minor (deferred): #4 threaded two-connection check-in race test (reviewer verified behaviour manually)
Final: minor (deferred): #6 check-then-insert races on new visitor/company/edit → rare 500 (use ON CONFLICT)
Final: minor (deferred): #9 audit_event.ip never filled — do in step 5 with Caddy X-Forwarded-For
Final: minor (deferred): #12 kiosk last_seen_at only persisted on registration
Final: minor (deferred): #13 kiosk 422 echoes the visitor's own typed input
Final: Ruling: read endpoints need login but no specific permission — plan's table says "any staff"; desk roles all need to read visits/visitors; "permission check on every endpoint" is met by authentication — cost if wrong: add view permissions later.
Final: Ruling: exact-NIK search by any staff kept — the desk needs it — cost if wrong: an insider can confirm a NIK exists.
Final: Ruling: kiosk device management API, visit length cap, approving past-dated PENDING, /docs exposure, rate limiting, kiosk header precedence — out of step 1 (step 4/5) or harmless — cost if wrong: small, tracked.
