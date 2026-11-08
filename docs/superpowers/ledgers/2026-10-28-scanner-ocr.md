# SDD ledger — plan: docs/superpowers/plans/2026-10-28-scanner-ocr.md
User asleep; asked to continue until all finished. No merge to main.
Pre-flight: T2 engine → T3 parse → T4 router; T4 pending → T5 claim. Produced before consumed.
Task 1: Ruling: copied scan.py chdir changed to its own dir (ops/ sits next to it in agent/driver_linux) — the only edit to the vendored driver; driver_linux excluded from ruff to keep it byte-identical otherwise — cost if wrong: none.
Task 1: Ruling: status() also returns "busy" while a scan runs (plan's Protocol listed connected/disconnected) — the UI needs it — cost if wrong: none.
Task 1: Hardware smoke on this PC: /status → connected; /scan timeout 3, no card → 408 no_card after ~4 s; no vms-scan temp dirs left. A real card scan needs a person (left for user).
Task 1: complete (commits 81c31ec..80f1312, tests: bash -c 'cd agent && uv run pytest' → 12 passed in 2.73s)
Task 2: Ruling: real-sample benchmark moved to the end of Task 3 — its booleans (nik found/valid, dob consistent) need the parsers — cost if wrong: none.
Task 2: complete (commits 80f1312..a2a443d, tests: bash -c 'cd backend && uv run pytest tests/ocr' → 2 passed in 2.23s)
Task 3: Ruling: real-sample benchmark prints booleans/timings/warning codes only; diagnosis used masked line shapes (digits→9, non-label words→a) — no card text left the machine — cost if wrong: none.
Task 3: Finding: RapidOCR splits "Label" and ": value" into separate boxes on one row → birth/sex never found. merge_rows() joins boxes by y — test_label_and_value_boxes_on_one_row_are_joined RED→GREEN.
Task 3: Finding: Linux KTP scan read NIK as 17 digits (guilloche) → 16-digit window chosen by matching the printed birth date, else low confidence + nik_uncertain — tests RED→GREEN.
Task 3: Benchmark (RapidOCR, CPU, 2 faces): Linux KTP id/name/birth/sex all found, NIK agrees with DOB (conf 0.99); Linux SIM id+name found (birth/sex not); Windows samples: id+name found in all 4 runs, birth/sex in one pair. 4.7–9.3 s per card (two faces). Tesseract not benchmarked (not installed; RapidOCR met the bar).
Task 3: complete (commits a2a443d..4946bf9, tests: bash -c 'cd backend && uv run pytest tests/ocr' → 19 passed in 2.19s)
Task 4: Ruling: uploads are always re-encoded to JPEG q90 (strips EXIF/GPS, normalises format) and Pillow MAX_IMAGE_PIXELS=40M guards decompression bombs — cost if wrong: slight quality loss.
Task 4: Ruling: when no data side is found, the first image is still stored and a token returned — the visitor may continue with manual entry and the visit still has an ID image — cost if wrong: an unreadable image is kept.
Task 4: Ruling: storage.path_for() refuses keys that resolve outside media_dir — defence in depth; keys are server-built — cost if wrong: none.
Task 4: complete (commits 6764c59..d85be68, tests: bash -c 'cd backend && uv run pytest' → 204 passed in 28.92s)
Task 5: Ruling: every token failure (unknown/other kiosk/used/expired/wrong ID type) returns the same 422 invalid_document — reveals nothing about other kiosks' tokens — cost if wrong: harder kiosk debugging.
Task 5: Ruling: ID image copied into visitors/ inside the transaction, pending file deleted only after commit (an aborted tx leaves at most a harmless orphan, never a row without a file) — cost if wrong: orphan files.
Task 5: Ruling: tests now always use a temp media dir (autouse isolated_media) — tests can never write into the real media/ — cost if wrong: none.
Task 5: complete (commits d85be68..77ff0a8, tests: bash -c 'cd backend && uv run pytest' → 216 passed in 30.63s)
Task 6: complete (commits 77ff0a8..339522c, tests: bash -c 'cd backend && uv run pytest && cd ../agent && uv run pytest' → 12 passed in 3.01s)
Final review: fresh reviewer (opus) — With fixes. 0 Critical, 3 Important, 11 Minor.
Final: fixed I1 unbounded request bodies — test_huge_body_rejected_before_auth RED→GREEN (Content-Length check; chunked bodies capped at the proxy, documented as shortcut)
Final: fixed I2 OCR engine 500 on extreme aspect ratio — test_extreme_aspect_ratio_image_is_not_a_500 RED→GREEN
Final: fixed I3 prefill exposure — test_returning_prefill_masks_contact_and_is_audited, test_no_prefill_when_the_number_is_uncertain, test_keep_contact_uses_stored_phone_and_email RED→GREEN
Final: Ruling: M3 (document kind default-allow; 404-before-403) re-graded Important (ID data) — fixed: test_permission_checked_before_file_existence RED→GREEN
Final: Ruling: M4 (agent DNS rebinding) re-graded Important (a rebinding page could trigger scans and read card images) — fixed: test_foreign_host_header_rejected RED→GREEN
Final: minor (deferred): M1 orphan image files when a commit fails (no row, never purged)
Final: minor (deferred): M2 images 40–80 MP fully decoded before the bomb check
Final: minor (deferred): M5 agent cancel race before _proc is set; stale /tmp/vms-scan-* after agent kill; cancel test lacks temp-dir assertion; missing PNG → bare 500
Final: minor (deferred): M6 concurrent purge_expired can 500 (StaleDataError)
Final: minor (deferred): M7 PendingDocument.claimed_at never written (row deleted on claim)
Final: minor (deferred): M8 parse.py date pivot uses date.today() not app clock
Final: minor (deferred): M9 face_photo max_length vs FACE_PHOTO_BYTES inconsistent (413 vs 422)
Final: minor (deferred): M10 OCR runs for LAINNYA with ocr=true
Final: minor (deferred): M11 VisitorDocument.ocr keeps parsed DOB/sex (data minimisation note)
