# Integration API (v1)

For other systems that register visitors into the DJP VMS, such as the building-floor VMS. Base path:
`https://<server>/api/integration/v1`. Interactive docs with editable samples: `https://<server>/api/integration/docs`.

## Access
- Every request sends `X-Api-Key: <key>`. The VMS administrator creates the key in **Pengguna & Role → Access Keys →
  New API key** (or `vms-admin create-api-key --name "..."`). It is shown once.
- A key can be limited to the caller's IP addresses / ranges. From anywhere else it gets `403 ip_not_allowed`.
- Deleting the key in the admin refuses it at once (`401 invalid_api_key`).

## Flow
1. `GET /options`: identity types, visit purposes and floors, with their ids. Purposes and floors are Master Data and
   can change, so read them here instead of hardcoding them.
2. Optional: `POST /visitors/lookup` with the ID number. A returning visitor's stored data comes back to prefill the
   form; `data` is `null` for a new person.
3. `POST /uploads` once per image (ID card, face photo), as a file (`multipart/form-data`, field `file`). Each call
   returns an `upload_id`.
4. `POST /visits` with the visitor and visit data and the two upload ids. The visit is **PENDING** until Seksi
   PERKASA approves it in the VMS; the visitor shows the returned `ticket_code` at the front desk.

```bash
K=<api key>; S=https://<server>/api/integration/v1
curl -H "X-Api-Key: $K" $S/options
curl -H "X-Api-Key: $K" -F file=@ktp.jpg   $S/uploads      # → data.upload_id, e.g. upl_NhpOxkt-8EpREZNC
curl -H "X-Api-Key: $K" -F file=@wajah.jpg $S/uploads
curl -H "X-Api-Key: $K" -H "Content-Type: application/json" -d @visit.json $S/visits
```

## `POST /visits` fields
| Field | | Rule |
|---|---|---|
| `id_type_id` | mandatory | an id from `GET /options` → `id_types` |
| `id_number` | mandatory | the type's `format`, `min_length`, `max_length`, `charset` from `GET /options` (KTP: 16-digit NIK) |
| `name` | mandatory | at most 100 characters |
| `phone` | mandatory | Indonesian mobile number, e.g. `081234567890` or `+6281234567890` |
| `email` | mandatory | at most 100 characters |
| `company` | mandatory | company or institution, at most 100 characters |
| `purpose_id` | mandatory | an id from `GET /options` → `purposes` |
| `floor_id` | mandatory | an id from `GET /options` → `floors` |
| `start_date` | mandatory | `YYYY-MM-DD`, today or later (server time, WIB) |
| `end_date` | mandatory | `YYYY-MM-DD`, not before `start_date` |
| `details` | mandatory | what the visit is for, at most 500 characters |
| `id_card` | mandatory | an `upload_id` from `POST /uploads` |
| `document_number` | optional | letter / document number, at most 50 characters |
| `face_photo` | optional | an `upload_id` from `POST /uploads` |

A visitor already known by the same ID type and number is updated with the data sent (name, phone, email, company);
a new ID number creates a new visitor. Visits with devices brought into the Data Center are registered at the kiosk
or by an employee, not here.

## Images
- JPEG or PNG, at most 3 MB per file. A face photo must stay under 1 MB once re-encoded.
- Each image is checked when uploaded (a PDF, a renamed or broken file is refused), then re-encoded as a clean JPEG:
  hidden metadata such as GPS location is removed, and transparent backgrounds become white.
- An `upload_id` works **once**, for **the key that uploaded it**, for **1 hour**. Unused uploads are deleted
  automatically.

## Responses
Every answer has the same shape. `code` repeats the HTTP status; `request_id` is also the `X-Request-ID` header.
Send your own `X-Request-ID` and it is kept, so both sides can trace one call. Quote it when reporting a problem.
```json
{"success": true, "code": 201, "message": "Visit registered; it waits for approval by Seksi PERKASA.",
 "data": {"ticket_code": "YZAXBS56", "status": "PENDING"},
 "timestamp": "2026-11-15T12:23:10.830623Z", "request_id": "8f282cdf35f64361a0be8d0fc504e58d"}

{"success": false, "code": 422, "message": "The request is invalid. See error.details for each field.",
 "error": {"type": "validation_error", "details": [{"field": "phone", "message": "Field required"}]},
 "timestamp": "2026-11-15T12:23:11.002113Z", "request_id": "a0315c3103194bed984ea9758cb0b36e"}
```
Branch on `error.type`; `message` is for people and may change.

| Status | `error.type` | Meaning |
|---|---|---|
| 401 | `invalid_api_key` | missing, wrong or deleted key |
| 403 | `ip_not_allowed` | the key may not be used from this address |
| 404 | `not_found` | unknown path |
| 413 | `image_too_large`, `payload_too_large` | file over 3 MB, or body over 8 MB |
| 422 | `validation_error` | fields missing or out of rule; `error.details` lists them |
| 422 | `invalid_id_type`, `invalid_number` | unknown `id_type_id`; `id_number` breaks the type's format |
| 422 | `invalid_characters` | a text field or the query string contains a NUL character (`\u0000`) |
| 422 | `invalid_reference` | unknown `purpose_id` or `floor_id` |
| 422 | `invalid_image` | the uploaded file is not a JPEG or PNG image |
| 422 | `invalid_upload` | unknown, expired, already used or another key's `upload_id` |
| 429 | `rate_limited` | limit reached; wait the seconds in `Retry-After` |
| 500 | `internal_error` | server error; quote `request_id` |

## Limits per key
60 requests per minute, 30 lookups per minute, 1,000 uploads and 500 visits per day.
