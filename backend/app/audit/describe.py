"""One plain Indonesian sentence per audit event, for the Log Aktivitas page and its Excel export."""

import re
from datetime import date
from typing import Any

# Same labels as frontend/src/admin/labels.ts ACTIVITY (tests/test_audit.py keeps the two in step).
ACTIVITY_LABEL = {
    "LOGIN": "Login",
    "LOGIN_FAILED": "Login gagal",
    "EXPORT": "Ekspor data",
    "APPROVE": "Menyetujui kunjungan",
    "REJECT": "Menolak kunjungan",
    "REGISTER": "Registrasi pengunjung",
    "CHECK-IN": "Check-in",
    "CHECK-OUT": "Check-out",
    "CREATE": "Menambah data",
    "UPDATE": "Memperbarui data",
    "DELETE": "Menghapus data",
    "VIEW_ID": "Melihat data identitas",
    "VIEW_ID_IMAGE": "Melihat foto identitas",
    "KIOSK_RETURNING_LOOKUP": "Cek pengunjung lama (kiosk)",
    "KIOSK_BUILDING_LOOKUP": "Cek Kartu Visitor gedung (kiosk)",
    "KIOSK_CREATE": "Membuat kiosk token",
    "KIOSK_UPDATE": "Mengubah kiosk token",
    "KIOSK_DELETE": "Menghapus kiosk token",
    "API_KEY_CREATE": "Membuat API key",
    "API_KEY_UPDATE": "Mengubah API key",
    "API_KEY_DELETE": "Menghapus API key",
    "BUILDING_SETTINGS_UPDATE": "Mengubah pengaturan Kartu Visitor",
}

FIELD = {
    "name": "nama", "phone": "no. HP", "email": "email", "id_type": "jenis identitas", "id_type_id": "jenis identitas",
    "id_number": "no. identitas", "company_id": "instansi", "role_id": "role", "active": "status aktif",
    "password": "kata sandi", "photo": "foto profil", "description": "keterangan", "sort_order": "urutan",
}  # fmt: skip
MASTER = {
    "floors": "lantai", "purposes": "keperluan", "escort-staff": "Seksi PERKASA", "device-types": "jenis perangkat",
    "device-brands": "merek perangkat",
}  # fmt: skip
STATUS = {"APPROVED": "disetujui", "PENDING": "menunggu", "REJECTED": "ditolak", "CANCELLED": "dibatalkan"}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
PARTICLES = {"bin", "binti", "van", "der", "de"}


def activity_label(code: str) -> str:
    return ACTIVITY_LABEL.get(code) or re.sub(r"[_.\-]+", " ", code).title()  # an action added later


def person_name(s: str) -> str:
    """ "BUDI BIN SANTOSO" -> "Budi bin Santoso"; mixed-case words and code-like values stay as typed."""
    if re.search(r"[@\d]", s):
        return s

    def word(i: int, w: str) -> str:
        if i > 0 and w.lower() in PARTICLES:
            return w.lower()
        if w not in (w.upper(), w.lower()):
            return w
        return re.sub(r"(^|[-'’(])(\w)", lambda m: m.group(1) + m.group(2).upper(), w.lower())

    return " ".join(word(i, w) for i, w in enumerate(s.split()))


def _str(v: Any) -> str:
    return v if isinstance(v, str) else ""


def _list(v: Any) -> str:
    return ", ".join(FIELD.get(f, str(f)) for f in v) if isinstance(v, list) else ""


def _day(v: Any) -> str:
    try:
        d = date.fromisoformat(v)
    except (TypeError, ValueError):
        return ""
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def describe(
    action: str, entity_type: str, entity_id: int | None, entity_name: str | None, detail: dict[str, Any] | None,
    description: str | None,
) -> str:  # fmt: skip
    if description:
        return description  # rows imported from the old system already carry a sentence
    d = detail or {}
    # Visitor names come from kiosks and the old system in any casing: those are re-cased. User and role names were
    # typed by an administrator and are shown as typed ("Auditor QA" stays "Auditor QA").
    recase = entity_type in ("visitor", "visit_request")
    shown = person_name(entity_name) if entity_name and recase else entity_name
    who = shown if shown else f"data #{entity_id}" if entity_id else ""
    ticket = f" (tiket {d['ticket_code']})" if _str(d.get("ticket_code")) else ""
    changed = _list(d.get("changed"))
    master = MASTER.get(entity_type[7:], "data master") if entity_type.startswith("master:") else ""
    match f"{action} {'master' if master else entity_type}":
        case "REGISTER visit_request":
            vc = _list(d.get("visitor_changed"))
            return f"{who} mendaftar kunjungan di kiosk{ticket}" + (f"; data diri diperbarui: {vc}" if vc else "")
        case "APPROVE visit_request":
            return f"Menyetujui kunjungan {who}{ticket}"
        case "REJECT visit_request":
            reason = _str(d.get("reason"))
            return f"Menolak kunjungan {who}{ticket}" + (f". Alasan: {reason}" if reason else "")
        case "CHECK-IN visit_request":
            return f"{who} masuk gedung{ticket}"
        case "CHECK-OUT visit_request":
            return f"{who} keluar gedung{ticket}"
        case "EXPORT report" | "EXPORT audit":
            span = f"{_day(d.get('from')) or 'awal'} – {_day(d.get('to')) or 'hari ini'}"
            status = STATUS.get(_str(d.get("status")), "")
            act = _str(d.get("action"))
            extra = ", ".join(
                x
                for x in (
                    status and f"status {status}",
                    act and f"aktivitas {activity_label(act)}",
                    _str(d.get("q")) and f'pencarian "{d["q"]}"',
                )
                if x
            )
            what = "laporan kunjungan" if entity_type == "report" else "log aktivitas"
            return f"Mengunduh {what} {span}" + (f" ({extra})" if extra else "") + f": {d.get('rows') or 0} baris"
        case "LOGIN user":
            return "Masuk ke dashboard admin"
        case "LOGIN_FAILED user":
            return f'Percobaan masuk gagal dengan username "{_str(d.get("username"))}"'
        case "CREATE user":
            return f"Menambah pengguna {who}" + (f" (@{d['username']})" if _str(d.get("username")) else "")
        case "DELETE user":
            return f"Menghapus pengguna {who}" + (f" (@{d['username']})" if _str(d.get("username")) else "")
        case "UPDATE user":
            if d.get("restored"):
                return f"Memulihkan akun pengguna {who}"
            if changed == "kata sandi":
                return f"Mengganti kata sandi {who}"
            if changed == "foto profil":
                return f"Mengganti foto profil {who}"
            return f"Mengubah pengguna {who}" + (f": {changed}" if changed else "")
        case "UPDATE visitor":
            return f"Mengubah data pengunjung {who}" + (f": {changed}" if changed else "")
        case "VIEW_ID visitor":
            via = " (formulir perangkat)" if d.get("via") == "device_form" else ""
            return f"Melihat nomor identitas lengkap {who}{via}"
        case "VIEW_ID_IMAGE visitor":
            return f"Membuka foto kartu identitas {who}"
        case "KIOSK_RETURNING_LOOKUP visitor":
            return f"Kiosk mengenali {who} sebagai pengunjung lama dan mengisi datanya otomatis"
        case "KIOSK_BUILDING_LOOKUP building_badge":
            badge = d.get("code") if "code" in d else d.get("badge")  # badge: rows from before the visitor_code change
            if d.get("found") is False:
                return f"Kiosk mencari Kartu Visitor {_str(badge)} di data gedung: tidak ditemukan"
            known = " (pengunjung lama)" if d.get("known") else ""
            return f"Kiosk mencari Kartu Visitor {_str(badge)} di data gedung{known}"
        case "CREATE master":
            return f'Menambah {master} "{_str(d.get("name"))}"'
        case "UPDATE master":
            return f'Mengubah {master} "{_str(d.get("name"))}"' + (f": {changed}" if changed else "")
        case "CREATE role":
            perms = d.get("permissions")
            return f"Membuat role {who}" + (f" dengan {len(perms)} permission" if isinstance(perms, list) else "")
        case "UPDATE role":

            def n(v: Any) -> int:
                return len(v) if isinstance(v, list) else 0

            return f"Mengubah permission role {who}: {n(d.get('added'))} ditambah, {n(d.get('removed'))} dicabut"
    return " ".join(x for x in (activity_label(action), who) if x) + ticket
