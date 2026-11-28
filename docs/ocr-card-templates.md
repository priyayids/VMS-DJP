# OCR card templates

Which fields the kiosk reads from each Indonesian ID card, where on the card, and how each is checked.
The code is `backend/app/ocr/parse.py`; the template that matched is stored with every scan
(`visitor_document.ocr.template`) and returned by `POST /kiosk/ocr` as `template`.

**Only two fields reach the form: the name and the ID number.** Birth date and sex are read only to cross-check the
number (and are kept in the scan's OCR record). Everything else on the card (address, religion, marital status,
occupation, blood type, expiry, issuer) is **never read into the system**. Every value is a suggestion that the
visitor confirms; low confidence or a failed check highlights the field.

## Choosing the template
| Card chosen on the kiosk | Template | How it is recognised |
|---|---|---|
| KTP | `KTP-el` | always |
| SIM | `SIM-2024` | a 16-digit number on the card (the NIK) |
| SIM | `SIM-legacy` | no 16-digit number; a 4-4-6 SIM number instead |
| NIP | `NIP` | always |
| Paspor | `PASPOR-TD3` | always (photo of the data page) |

The scanner returns both faces; the face with the most card keywords and long numbers is read
(`pick_data_side`), the other face is discarded.

## `KTP-el`: electronic KTP
Public format: Permendagri 74/2015 (elements: NIK, name, place/date of birth, sex, religion, marital status, blood
type, address, occupation, nationality, validity). Layout: `Label : value` on one line, NIK on top.

| Field | Read from | Check |
|---|---|---|
| ID number | the 16 digits after `NIK` (else the first 16-digit run) | encodes birth date (digits 7–12, women +40) and sex; must agree with the printed ones, else `nik_dob_mismatch` |
| Name | after `Nama :` (or the next line) | none; the visitor confirms |
| Birth date (check only) | the date after `Tempat/Tgl Lahir :` | must be a real date |
| Sex (check only) | `LAKI-LAKI` / `PEREMPUAN` after `Jenis Kelamin :` | |
| Not read | Gol. Darah, Alamat, RT/RW, Kel/Desa, Kecamatan, Agama, Status Perkawinan, Pekerjaan, Kewarganegaraan, Berlaku Hingga, issuing city/date | |

A 17-digit run (the background pattern read as an extra digit) is resolved by the birth-date check, else flagged
`nik_uncertain`.

## `SIM-2024`: SIM since July 2024
Public format: since July 2024 a new or renewed SIM uses the holder's **NIK as the SIM number** (one number for every
class), with Indonesian/English labels (`Nama/Name`, `Tempat, Tgl Lahir/Place, Date of Birth`, `Jenis Kelamin/Sex`).
Older SIMs stay valid until they expire.

| Field | Read from | Check |
|---|---|---|
| ID number | the 16-digit number on top (the NIK) | same NIK cross-check as the KTP |
| Name | the box **under** `Nama/Name` | none |
| Birth date (check only) | the box under `Tempat, Tgl Lahir`: `PLACE, DD-MM-YYYY` | |
| Sex (check only) | `PRIA` / `WANITA` under `Jenis Kelamin/Sex` | |
| Not read | class letter, vehicle class text, blood type, address, occupation, issuer (`Diterbitkan Oleh`), expiry date, QR | |

Values are taken from the box directly under their label and overlapping it horizontally, never from the same
printed row: the right-hand column (`Mobil Penumpang Pribadi`, `Sepeda Motor <= 250 cc`) shares rows with the data.
Because the number is the NIK, a SIM-2024 and a KTP find the same visitor.

## `SIM-legacy`: SIM before July 2024
Layout: SIM number `NNNN-NNNN-NNNNNN` (14 digits) on top, numbered fields without labels.

| Field | Read from | Check |
|---|---|---|
| ID number | the 12–14 digit SIM number | format only; it is **not** a NIK, so no cross-check and no match with a KTP |
| Name | field `1.` | none |
| Birth date (check only) | field `2.`: `PLACE, DD-MM-YYYY` | |
| Sex (check only) | `PRIA` / `WANITA` in field `3.` (`O - PRIA`) | |
| Not read | fields 4 (address), 5 (occupation), 6 (issuing region), expiry date, QR | |

The birth date is only taken after a `PLACE,`: the expiry date at the bottom stands alone and is never taken.

## `NIP`: staff card (ASN)
Public format: the NIP is 18 digits (Perka BKN 22/2007): `YYYYMMDD` birth date, `YYYYMM` CPNS start, `1` male /
`2` female, 3-digit serial. Card layouts differ per agency and no sample has been seen yet.

| Field | Read from | Check |
|---|---|---|
| ID number | the 18-digit run | birth date real, start year ≥ birth year + 17, sex digit 1 or 2; else `nip_invalid` |
| Birth date, sex (check only) | decoded from the NIP itself | |
| Name | the nearest text line above the NIP | none; always low confidence (highlighted) |

## `PASPOR-TD3`: passport data page
Public format: ICAO Doc 9303 TD3 (two MRZ lines of 44 characters), used by Indonesian and foreign passports.
Photographed with the kiosk camera.

| Field | Read from | Check |
|---|---|---|
| ID number | MRZ line 2, characters 1–9 | ICAO check digits (number, birth date, expiry, composite); else `mrz_check_failed` |
| Name | MRZ line 1: given names + surname | |
| Birth date, sex, nationality (check only) | MRZ line 2 | |
| Not read | the printed visual zone, expiry, place of birth, issuing office | |

## Lainnya (other ID)
Not offered on the kiosk since 2026-11-28. The type stays for older visitor records and for building visitor card
numbers that are not a 16-digit NIK (`docs/building-db.md`); nothing is read by OCR.

## Tests
`backend/tests/ocr/test_parse.py` has one OCR-shaped fixture per template (fictional people), including a SIM-2024
whose right-hand column shares the name row, the expiry date next to the birth date, and failed checks.
`tests/ocr/test_engine.py` runs a synthetic passport through the real OCR engine.
