# Scanner Agent + OCR Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:**
- A localhost scanner agent on the kiosk PC that reports status and scans both card faces.
- Server-side offline OCR that picks the data side and parses KTP / SIM / NIP / passport fields.
- A pending-document flow that attaches the ID image (and the face photo) to the visitor on registration.
- Authenticated, audited access to the images for the desk.

**Architecture:**
- `agent/` is its own small uv project (FastAPI). It holds a `ScanDriver` interface and a `LinuxReplayDriver` that runs
  the copied `scan.py` as a subprocess.
- The browser coordinates: it calls the agent on `http://127.0.0.1:8765`, then `POST /api/v1/kiosk/ocr` on the server.
- `backend/app/ocr/` has three parts:
  - `engine.py`: RapidOCR (onnxruntime, bundled models, offline)
  - `parse.py`: pure parsers, tested on synthetic text
  - `router.py`: endpoints
- `backend/app/documents/`: pending store (table + files), claim on registration, file serving.

**Tech Stack:** FastAPI, Pillow, pyusb + numpy (agent driver), `rapidocr_onnxruntime` (backend).

**Spec:** `docs/superpowers/specs/2026-10-28-backend-scanner-design.md` §3, §6.

## Global Constraints

- **Real ID images and OCR text are never printed, logged, committed, or sent off this machine.** The real-sample
  benchmark prints booleans and timings only.
- Agent:
  - binds `127.0.0.1` only
  - holds no credentials
  - one scan at a time (second → 409 `busy`)
  - deletes its temp dir, including the `.raw` file, after every scan, whatever the outcome
- Agent exit-code mapping, sent to the kiosk as `{"detail": {"code": N, "reason": ...}}`:

  | Exit code | HTTP | reason |
  |---|---|---|
  | 2 | 503 | `scanner_off` |
  | 3 | 408 | `no_card` |
  | 4 | 409 | `busy` |
  | 5 | 502 | `scan_failed` |
  | killed by cancel | 499 | `cancelled` |

- Agent CORS: allow origins from `VMS_AGENT_ALLOWED_ORIGINS` (comma list). Answer preflights with
  `Access-Control-Allow-Private-Network: true` (Chrome's local network access check).
- Images stored as JPEG quality 90. Only the data side is kept.
- Pending documents:
  - expire after 1 hour (purged on each OCR call)
  - are bound to the kiosk that created them
  - are single use
- `/kiosk/ocr` limits: at most 2 images, each at most 3 MB decoded, each must decode as an image.
- `POST /kiosk/visits` requires `document_token` (spec: every visit has an ID image).
- Viewing or downloading an `ID_CARD` image needs `visitor.view_id` and is audited as `VIEW_ID_IMAGE`. A
  `FACE_PHOTO` needs login only.
- Version: bump `VERSION` to `0.2.0` at the end; the agent reports its own `__version__` in `/status`.

## Review Focus

1. **Token misuse:**
   - another kiosk's `document_token` → 422 `invalid_document`
   - a used token → 422
   - an expired token → 422

   Tests in Task 5.
2. **The agent's temp dir with the raw scan is gone** after a scan that fails or is cancelled. Test in Task 1.
3. **OCR on a garbage image** (an all-white JPEG) → 200 with empty fields and the warning `no_data_side`, not a
   500. Test in Task 4.
4. **A NIK whose birth-date digits disagree with the parsed DOB** → the field is kept, confidence lowered, warning
   `nik_dob_mismatch`. Test in Task 3.
5. **An oversized or non-image upload** → 413 / 422 before OCR runs. Test in Task 4.

---

### Task 1: Agent with Linux replay driver
- **Files:**
  - Create `agent/pyproject.toml` (deps: fastapi, uvicorn, pyusb, numpy, pillow; dev: pytest, httpx2, ruff).
  - Create `agent/vms_agent/{__init__.py (__version__="0.2.0"), config.py, driver.py, main.py}`.
  - Copy `agent/driver_linux/{scan.py, replay.py, ops/*.jsonl}` from `plustekDocumentScanner`.
  - Create `agent/tests/{fake_scan.py, test_agent.py}` and `agent/README.md` (systemd unit + udev rule).
- `ScanDriver` protocol:
  - `status() -> "connected"|"disconnected"`
  - `scan(timeout: int) -> list[bytes]`: JPEG faces, raises `ScanError(code)`
  - `cancel() -> None`
- `LinuxReplayDriver(script: Path, python: str)`:
  - status via `usb.core.find(idVendor=0x07b3, idProduct=0x1808)`
  - scan runs `[python, script, tmp/card, --timeout N]` in `tempfile.TemporaryDirectory()` and reads
    `card_up.png`, `card_down.png` → JPEG
- Tests (driver pointed at `fake_scan.py`, which obeys `FAKE_SCAN_EXIT` / `FAKE_SCAN_SLEEP`):
  - `test_status_connected_and_disconnected` (monkeypatched usb find)
  - `test_scan_returns_two_jpegs`
  - `test_exit_codes_map_to_http` (parametrized 2/3/4/5)
  - `test_second_scan_while_busy_409`
  - `test_cancel_kills_scan`
  - `test_temp_dir_removed_after_failure` (Review Focus 2)
  - `test_cors_preflight_allows_private_network`
- Hardware smoke (this PC): `GET /status` → connected; `POST /scan {timeout: 3}` with no card → 408 `no_card`.
  A real card scan is left for the user (needs a person).

### Task 2: OCR engine + benchmark on real samples (local only)
- `backend/app/ocr/engine.py`: `read_lines(jpeg: bytes) -> list[Line]` with `Line(text: str, conf: float, box)`.
  Lazy singleton RapidOCR.
- `backend/scripts/ocr_benchmark.py <images...>`: prints only the timing per image, which face the picker chose,
  and booleans (nik_found, nik_valid_len, dob_consistent, name_found). It never prints text. Used once on the
  `plustekDocumentScanner/out` + `samples` images. Results go in the ledger.
- Test: `test_engine_reads_synthetic_text`: render "NIK : 3174012345670001" with Pillow's default font; the result
  contains the digits.

### Task 3: Parsers (pure)
`backend/app/ocr/parse.py`:
- `fix_digits(s) -> str` (O→0, I/l/|→1, B→8, S→5, Z→2, inside digit runs).
- `nik_info(nik) -> (date, sex) | None`.
- Parsers, each returning `Parsed(fields: dict[str,str], confidence: dict[str,float], warnings: list[str])`:
  - `parse_ktp(lines)`: NIK, name, birth_date, sex
  - `parse_sim(lines)`: the 16-digit number under the title → id_number; name
  - `parse_passport(lines)`: TD3 MRZ with check digits; id_number, name, birth_date, sex, nationality
  - `parse_nip(lines)`: 18-digit run, name heuristic, confidence ≤ 0.5
- `pick_data_side(faces: list[list[Line]], id_type) -> int | None`: keyword and digit-run score; None when neither
  face scores.
- Tests on synthetic line lists:
  - KTP happy path
  - KTP with O/I confusions
  - KTP female (+40 day)
  - KTP `nik_dob_mismatch` (Review Focus 4)
  - SIM
  - passport MRZ valid, and a bad check digit → warning `mrz_check_failed`
  - NIP
  - pick_data_side (KTP back face loses), and no_data_side

### Task 4: `/kiosk/ocr` + pending documents
- Migration `0003_pending_document`: `pending_document(id, token unique, kiosk_id FK, id_type, source SCANNER|CAMERA,
  sha256, storage_key, ocr jsonb, created_at, claimed_at)`. Files live in `media/pending/{token}.jpg`.
- `POST /api/v1/kiosk/ocr {id_type, source, images: [base64...], ocr: bool = true}` (kiosk auth) →
  `{fields, confidence, warnings, document_token, returning?}`:
  - `returning` (when the parsed id matches a live visitor) = `{name, phone, email, company,
    last_visit: {purpose_id, floor_id, details, devices, escort_staff_id, seksi_pkl_user_id} | null}`
  - `ocr=false` (manual entry, photo only) stores the image and returns empty fields
- Tests:
  - `test_ocr_returns_fields_and_token` (engine monkeypatched with synthetic lines)
  - `test_garbage_image_no_data_side` (Review Focus 3, real engine on a white JPEG)
  - `test_oversized_and_non_image_rejected` (Review Focus 5)
  - `test_returning_visitor_prefill`
  - `test_photo_only_mode_skips_ocr`
  - `test_expired_pending_purged`
  - `test_requires_kiosk`

### Task 5: Claim on registration, face photo, document access
- `RegisterIn.document_token` becomes required, and `face_photo: str | None` (base64 JPEG ≤ 1 MB) is added.
- Registration:
  - claims the token (same kiosk, unexpired, unclaimed; else 422 `invalid_document`)
  - moves the file to `visitors/{visitor_id}/id_card/{doc_id}.jpg` and creates `VisitorDocument(kind=ID_CARD,
    source=pending.source, ocr=pending.ocr, visit_request_id)`
  - stores a face photo the same way as `FACE_PHOTO`
- Routes (staff):
  - `GET /visitors/{id}/documents` → list
  - `GET /documents/{id}/file` → image bytes (ID_CARD: `visitor.view_id` + audit `VIEW_ID_IMAGE`)
- Tests:
  - `test_register_claims_document`
  - `test_token_misuse_rejected` (Review Focus 1, parametrized: other kiosk / used / expired)
  - `test_face_photo_stored`
  - `test_id_image_requires_view_id_and_is_audited`
  - `test_face_photo_viewable_by_staff`
  - update existing registration tests to send a token

### Task 6: Wrap-up
- `VERSION` → 0.2.0, CHANGELOG, `backend/README.md` OCR section, `agent/README.md`.
- Full checks green (backend + agent). Hardware smoke recorded. Commit and push.
