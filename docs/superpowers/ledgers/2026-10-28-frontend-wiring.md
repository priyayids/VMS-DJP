# SDD ledger — plan: docs/superpowers/plans/2026-10-28-frontend-wiring.md
User asleep; continue until all finished. No merge to main.
Pre-flight: T1 backend endpoints → T2 api client types → T3/T4 pages. Produced before consumed.
Task 1: Ruling: dashboard is readable by any staff (counts + pending list, masked) — Security's landing page needs 'inside' — cost if wrong: Security sees pending counts.
Task 1: complete (commits d94c9c3..8b2a030, tests: bash -c 'cd backend && uv run pytest' → 220 passed in 43.39s)
Task 2: complete (commits 8b2a030..54ff221, tests: bash -c 'cd frontend && npm run build >/dev/null && echo build-ok' → build-ok)
Task 3: Ruling: fast lane validates the personal step, refills visit+devices from last_visit, and goes to Review — unless the last purpose/floor was deactivated since, then to the Visit step — cost if wrong: one extra screen.
Task 3: Ruling: face photo becomes skippable when the kiosk camera is unavailable (backend face_photo is optional; the ID image stays mandatory) — replaces the prototype's fake-photo button — cost if wrong: some visits without a face photo.
Task 3: Ruling: kiosk masters reload each time the kiosk returns to the screensaver — admin changes reach the next visitor without a reload — cost if wrong: one request per visitor.
Task 3: Ruling: temporary NIP/LAINNYA entries added to admin Visitors + prototype mockApi only so the build passes; both are replaced in Task 4/5.
Task 3: complete (commits 54ff221..f4e1b88, tests: bash -c 'cd frontend && npm run build >/dev/null && echo build-ok' → build-ok)
Task 4: Ruling: visitor edit makes id_type/id_number optional (omitted = keep) — Seksi PKL has visitor.edit but not visitor.view_id and could otherwise never save — test_edit_without_id_fields_keeps_the_number RED→GREEN.
Task 4: Ruling: admin lists fetch ≤200 rows and paginate client-side (shortcut comments in Requests/Visitors/Log/Report); CSV export has all rows — cost if wrong: a tab with >200 rows needs search to reach older ones.
Task 4: Ruling: "add visitor" removed from admin — visitors come only from the kiosk or the import (every visit needs an ID image) — cost if wrong: desk can't pre-register someone.
Task 4: Ruling: Visits desk offers "Setujui & Check-in" directly on a PENDING ticket for users holding both permissions — matches prod reality (approve+check-in within a minute) — cost if wrong: none (server checks both perms).
Task 4: complete (commits f4e1b88..198a176, tests: bash -c 'cd frontend && npm run build >/dev/null && echo build-ok && cd ../backend && uv run pytest' → 229 passed in 31.67s)
Task 5: Finding: e2e showed OCR may drop the space between name words on tight fonts ("BUDICONTOH"); the field stays editable and is labelled "dari kartu · periksa" — e2e asserts letters, not spacing. Real-card benchmark still found names; worth watching with real users.
Task 5: E2E SMOKE PASSED: kiosk enrolment, scanner→OCR fill, fake-camera face photo, double-tap submit = one visit, Approve & Check-in, check-out by lowercase ticket, invalid session → login.
Task 5: complete (commits 198a176..1bbfa61, tests: bash -c 'cd backend && uv run --with playwright python ../scripts/e2e_smoke.py' → E2E SMOKE PASSED)
Final review: fresh reviewer (opus) — With fixes. 0 Critical, 5 Important, 13 Minor.
Final: fixed #1 CSV formula injection — test_csv_neutralises_formulas_from_kiosk_input RED→GREEN, suite 231/231
Final: fixed #5 /roles needs role.manage while user forms need it — test_role_list_readable_with_user_manage_only RED→GREEN
Final: fixed #2 Visits desk silent failures, #3 kiosk misleading rejection message, #4 NIK edit keeps other person's contact — frontend has no unit-test runner: verified by build + e2e smoke rerun (PASSED); Ruling: no frontend unit tests added — cost if wrong: these UI paths are only covered by reasoning + build.
Final: Ruling: #6 (response after idle reset leaks token/ticket into next visitor's session) re-graded Important — fixed with alive/mounted guards (build + e2e)
Final: Ruling: #7 (no fetch timeout → endless spinners) re-graded Important — 60 s AbortSignal.timeout in raw()
Final: minor (deferred): #8 StrictMode dev-only stale scanning ref after remount
Final: minor (deferred): #9 stale masked phone/email/company after a later non-returning read in the same session
Final: minor (deferred): #10 every OCR failure shows "kartu tidak terbaca"
Final: minor (deferred): #11 revoked kiosk token shows "offline, retrying" instead of "not enrolled"
Final: minor (deferred): #12 any /auth/me failure at boot clears the token (should be 401 only)
Final: minor (deferred): #13 silent load errors in Visitors/Requests drawers
Final: minor (deferred): #14 report last_check_out shows an old check-out while a later entry is open
Final: minor (deferred): #15 ilike wildcards in report q not escaped; CSV silently capped at 50,000 rows
Final: minor (deferred): #16 dashboard empty-state during load; stat tiles link to routes without permission
Final: minor (deferred): #17 Master EditRow inputs lack aria-labels
Final: minor (deferred): #18 roles matrix: saving one role discards unsaved toggles on others; own permissions stale until re-login
