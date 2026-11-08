# SDD ledger — plan: docs/superpowers/plans/2026-10-28-legacy-import.md
Branch: feat/backend-foundation (continuing; user reviews everything at the end)
User waived per-plan review gates ("i will do the review later after all implemented, continue").
Pre-flight: T2 transform → T3/T4 importer; T3 Report → T4/T5; T4 migration 0002 → T5 — produced before consumed.
Task 1: complete (commits 0655a81..ea4abf1, tests: bash -c 'cd backend && uv run pytest' → 125 passed in 18.91s)
Task 2: Ruling: image_ref also rejects '..' paths and only accepts [\w.-] names — legacy paths become file paths on disk; no traversal — cost if wrong: a strange-but-valid legacy filename is reported unavailable.
Task 2: complete (commits ea4abf1..40e5e0b, tests: bash -c 'cd backend && uv run pytest' → 151 passed in 26.36s)
Task 3: Ruling: Report separates final outcomes (imported/merged/archived/rejected, must sum to "in") from notes (repaired, needs_review, unmatched) that tag a row without changing its outcome — the plan listed "repaired" as an outcome, which would double-count — cost if wrong: none.
Task 3: Ruling: a legacy visitor whose ID already exists as a live new-system visitor is adopted (legacy_id set) instead of duplicated — makes a rerun after go-live safe — cost if wrong: kiosk-edited contact data is overwritten by legacy values on rerun.
Task 3: complete (commits 40e5e0b..206e439, tests: bash -c 'cd backend && uv run pytest' → 157 passed in 27.60s)
Task 4: Ruling: a visit with NULL start_date is rejected (missing_start_date) — none in the real dump; a visit needs a date — cost if wrong: one rejected row.
Task 4: Ruling: an unmatched master/seksi keeps the visit (NULL field + note) instead of rejecting it — history over completeness — cost if wrong: some visits show "–" for purpose/floor.
Task 4: complete (commits 206e439..5236bc3, tests: bash -c 'cd backend && uv run pytest' → 165 passed in 30.72s)
Task 5: Ruling: an image counts in table "images" (in = non-empty legacy paths); merged/rerun duplicates are deduped by (visitor, sha256) and still count as imported — cost if wrong: none.
Task 5: Ruling: files are copied after the DB commit via a .part file + atomic rename, and every found file is re-queued against its stored key so a rerun repairs missing copies — cost if wrong: none.
Task 5: complete (commits 5236bc3..2e6f317, tests: bash -c 'cd backend && uv run pytest' → 170 passed in 34.47s)
Task 6: Finding: MySQL matched visitor uuids case/space-insensitively (5 visits had 'NNN ' trailing spaces); importer now uses ref_key() — test_visitor_uuid_matches_like_mysql RED→GREEN.
Task 6: Ruling: 28 visits whose visitor was deleted in the legacy system stay rejected (no placeholder person invented); their entry rows survive in legacy_attendance_archive as orphan_ticket with the visitor ref — cost if wrong: those 28 visits don't show in the visit list.
Task 6: Real run (counts only): visitors in 3322 → 3263 imported + 59 merged (1313 needs_review: 284 no id, 310 18-digit "KTP" = likely NIP, many 9-digit old NIP); visits 11967 → 11939 + 28 rejected missing_visitor (311 missing_master notes, 2 repaired dates, 0 seksi unmatched); checks 26708 → 6772 attendance + 19936 archived (19927 no_ticket, 7 orphan, 2 extra_open); audit 19949; images 6063 refs → 1248 imported (1247 files after sha dedupe), 668 missing_file (not in backup zip either), 4147 unavailable_legacy_path. Second run: identical summary. 70 s per run.
Task 6: complete (commits 2e6f317..5b53e9f, tests: bash -c 'cd backend && uv run pytest' → 171 passed in 25.23s)
Final review: fresh reviewer (opus) — With fixes. 0 Critical, 4 Important, 9 Minor.
Final: fixed #1 stale media file kept after DB reset — test_stale_media_file_with_other_content_is_replaced RED→GREEN
Final: fixed #2 wrong-person merges — test_shared_number_with_a_different_name_is_not_merged RED→GREEN (real dump: 6 un-merged)
Final: Ruling: #3 open legacy entries — visits that ended before cutover day → archived never_checked_out; out<in → closed at check-in (not reopened) — test_no_stale_legacy_visitor_shows_as_inside RED→GREEN; real dump inside 105→0 — cost if wrong: someone truly inside at cutover (visit still valid) — kept open by rule.
Final: fixed #4 rerun reverts passwords/roles/check-outs — test_rerun_keeps_password_and_role_changed_in_new_system + test_rerun_keeps_checkout_done_in_new_system RED→GREEN
Final: Ruling: #5 (traceback PII) re-graded Important — fixed: test_target_engine_hides_sql_parameters RED→GREEN
Final: Ruling: #10 (archive fallback strips uuids) re-graded Important (misattribution) — fixed: test_archive_fallback_only_for_numeric_refs RED→GREEN
Final: minor (deferred): #6 mysql readiness via socket may hit the init server (loud failure; rerun fixes); load stderr swallowed
Final: minor (deferred): #7 legacy passwords >72 bytes can never log in under bcrypt 5 (admin can reset)
Final: minor (deferred): #8 legacy images always labelled PNG; captured_at not set
Final: minor (deferred): #9 identical bytes for photo and ID card collapse into one document
Final: minor (deferred): #11 legacy columns dropped (visit check_in/out, work_unit, department, accompanying_staff_document, visitor.address) not listed in report
Final: minor (deferred): #12 rerun with a newer dump doesn't reconcile rows that disappeared
Final: minor (deferred): #13 bcrypt timing signal on legacy accounts; import not itself audited; media symlinks followed
