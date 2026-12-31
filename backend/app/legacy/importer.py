"""Legacy MySQL -> new schema. Runs inside the caller's transaction; the caller commits (or rolls back) once."""

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.audit.models import AuditEvent
from app.cli import seed_defaults
from app.core import clock
from app.core.db import Base
from app.core.normalize import normalize_id_number, normalize_phone, normalize_ticket
from app.legacy import transform as t
from app.legacy.models import LegacyAttendanceArchive
from app.legacy.report import Report
from app.masters.models import DeviceBrand, DeviceType, Floor, SeksiStaff, VisitPurpose
from app.rbac.models import Role
from app.visitors.models import Visitor, VisitorDocument, id_type_id
from app.visitors.router import resolve_company
from app.visitors.validation import clean_id_number
from app.visits.models import Attendance, VisitDevice, VisitRequest


def ref_key(value: str | None) -> str:
    """Legacy uuids were compared by MySQL case- and trailing-space-insensitively; match them the same way."""
    return (value or "").strip().lower()


ROLES = {"Super Administrator": "SUPER_ADMIN", "Seksi PKL": "SEKSI_PKL", "Security": "SECURITY"}
MASTERS = {  # legacy table -> (model, name column, description column)
    "tbl_master_floor": (Floor, "floor", "description"),
    "tbl_master_visit_purpose": (VisitPurpose, "visit_purpose", None),
    "tbl_master_accompanying_staff": (SeksiStaff, "staff_name", None),
    "tbl_master_device_type": (DeviceType, "device_type", None),
    "tbl_master_device_brand": (DeviceBrand, "device_brand", None),
}


@dataclass
class Ctx:
    src: Engine
    db: Session
    report: Report
    users_by_username: dict[str, int] = field(default_factory=dict)
    pkl_by_name: dict[str, int] = field(default_factory=dict)
    masters: dict[str, tuple[dict[str, int], dict[int, int]]] = field(default_factory=dict)
    visitor_by_uuid: dict[str, int] = field(default_factory=dict)
    visitor_by_number: dict[str, int] = field(default_factory=dict)
    visit_by_ticket: dict[str, int] = field(default_factory=dict)
    visit_end: dict[int, date] = field(default_factory=dict)
    media_src: Path | None = None
    copies: list[tuple[Path, str]] = field(default_factory=list)  # (legacy file, storage key) to copy after commit

    def rows(self, sql: str) -> list[Any]:
        with self.src.connect() as c:
            return list(c.execute(text(sql)).mappings())

    def existing(self, model: type[Base]) -> dict[int, Any]:
        return {o.legacy_id: o for o in self.db.query(model).filter(model.legacy_id.isnot(None))}  # type: ignore[attr-defined]

    def company(self, raw: str | None) -> int | None:
        name = " ".join((raw or "").split())
        if not name or name == "-":
            return None
        company = resolve_company(self.db, name)
        self.report.company_spellings[company.normalized_name].add(name)
        return company.id


def import_users(ctx: Ctx) -> None:
    from app.users.models import AppUser

    rows = ctx.rows("SELECT * FROM tbl_user ORDER BY id")
    ctx.report.source("tbl_user", len(rows))
    roles = {r.code: r.id for r in ctx.db.query(Role)}
    have = ctx.existing(AppUser)
    # Accounts made on the new server keep their username: an old account with the same name is not imported, and its
    # history (approvals, check-ins, audit) is linked to the new-server account instead (owner, 2026-12-31).
    local = {
        u.username.strip().lower(): u
        for u in ctx.db.query(AppUser).filter(AppUser.legacy_id.is_(None), AppUser.active.is_(True))
    }
    for r in rows:
        code = ROLES.get((r["usergroup"] or "").strip())
        if code is None:
            ctx.report.outcome("tbl_user", "rejected", r["id"], "unknown_usergroup")
            continue
        user = have.get(r["id"])
        taken = local.get(r["username"].strip().lower())
        if user is None and taken is not None:
            ctx.users_by_username[taken.username.lower()] = taken.id
            if code == "SEKSI_PKL":  # old visits name their officer by the old account's name
                ctx.pkl_by_name[t.person_key(" ".join(r["name"].split()))] = taken.id
            ctx.report.outcome("tbl_user", "merged", r["id"], "username_on_new_server")
            continue
        if user is None:
            # Password and role only on creation: a rerun after go-live must not undo changes made in the new system.
            # Legacy bcrypt hashes are kept; login upgrades them to argon2 (auth.security.needs_rehash).
            user = AppUser(legacy_id=r["id"], password_hash=r["password"], role_id=roles[code])
            ctx.db.add(user)
        user.username, user.name = r["username"].strip(), " ".join(r["name"].split())
        ctx.db.flush()
        ctx.users_by_username[user.username.lower()] = user.id
        if code == "SEKSI_PKL":
            ctx.pkl_by_name[t.person_key(user.name)] = user.id
        ctx.report.outcome("tbl_user", "imported")


def import_masters(ctx: Ctx) -> None:
    for table, (model, name_col, desc_col) in MASTERS.items():
        rows = ctx.rows(f"SELECT * FROM {table} ORDER BY id")
        ctx.report.source(table, len(rows))
        have = ctx.existing(model)
        # As for accounts: an entry made on the new server with the same name is used, not doubled in the lists.
        local = {
            " ".join(m.name.split()).lower(): m
            for m in ctx.db.query(model).filter(model.legacy_id.is_(None), model.active.is_(True))
        }
        by_uuid, by_id = {}, {}
        for r in rows:
            name = " ".join((r[name_col] or f"(tanpa nama {r['id']})").split())
            taken = local.get(name.lower())
            if r["id"] not in have and taken is not None:
                by_uuid[ref_key(r["uuid"])], by_id[r["id"]] = taken.id, taken.id
                ctx.report.outcome(table, "merged", r["id"], "name_on_new_server")
                continue
            item = have.get(r["id"]) or model(legacy_id=r["id"])
            item.name = name
            item.description = r[desc_col] if desc_col else None
            ctx.db.add(item)
            ctx.db.flush()
            by_uuid[ref_key(r["uuid"])], by_id[r["id"]] = item.id, item.id
            ctx.report.outcome(table, "imported")
        ctx.masters[table] = (by_uuid, by_id)


def import_visitors(ctx: Ctx) -> None:
    rows = ctx.rows("SELECT * FROM tbl_visitor ORDER BY id")
    ctx.report.source("tbl_visitor", len(rows))
    groups: dict[tuple[str, str] | int, list[Any]] = {}
    for r in rows:
        kind = t.id_type(r["identity_type"])
        number = normalize_id_number(kind, r["identity_number"] or "")
        groups.setdefault((kind, number) if number else r["id"], []).append(r)

    have = ctx.existing(Visitor)
    for key, members in groups.items():
        # The most recently updated legacy row holds the freshest contact details.
        survivor = max(members, key=lambda r: (r["updated_at"], r["id"]))
        number = key[1] if isinstance(key, tuple) else None
        same, others = [], []
        for r in members:
            (same if r is survivor or _same_person(r["name"], survivor["name"]) else others).append(r)
        visitor = _upsert_visitor(ctx, have, survivor, number)
        for r in same:
            ctx.visitor_by_uuid[ref_key(r["uuid"])] = visitor.id
            ctx.report.outcome(
                "tbl_visitor",
                "imported" if r is survivor else "merged",
                r["id"],
                None if r is survivor else "duplicate_id",
            )
        # A shared number under a different name is junk or someone else's ID: never merge two people's histories.
        for r in others:
            own = _upsert_visitor(ctx, have, r, None)
            ctx.visitor_by_uuid[ref_key(r["uuid"])] = own.id
            ctx.report.note("tbl_visitor", r["id"], "id_shared_different_name")
            ctx.report.outcome("tbl_visitor", "imported")
        if number:
            ctx.visitor_by_number[number] = visitor.id


def _same_person(a: str | None, b: str | None) -> bool:
    ka, kb = t.person_key(a or ""), t.person_key(b or "")
    return bool(ka) and (ka == kb or t.match_person(a, {kb: 1}) == 1 or t.match_person(b, {ka: 1}) == 1)


def _upsert_visitor(ctx: Ctx, have: dict[int, Any], row: Any, number: str | None) -> Visitor:
    kind = t.id_type(row["identity_type"])
    visitor = have.get(row["id"])
    if visitor is None and number:  # adopt a visitor registered in the new system with the same ID
        visitor = (
            ctx.db.query(Visitor)
            .filter_by(id_type_id=id_type_id(ctx.db, kind), id_number=number, deleted_at=None)
            .one_or_none()
        )
    if visitor is None:
        visitor = Visitor()
        ctx.db.add(visitor)
    try:
        valid = bool(number) and clean_id_number(kind, number) == number
    except ValueError:
        valid = False
    visitor.legacy_id, visitor.id_type_id, visitor.id_number = row["id"], id_type_id(ctx.db, kind), number
    visitor.name = " ".join((row["name"] or "(tanpa nama)").split())[:150]
    visitor.phone = normalize_phone(row["phone_number"] or "") or None
    visitor.email = (row["email"] or "").strip() or None
    visitor.company_id = ctx.company(row["company"])
    visitor.needs_review = not valid
    ctx.db.flush()
    if not valid:
        ctx.report.note("tbl_visitor", row["id"], "needs_review_id")
    return visitor


def import_visits(ctx: Ctx) -> None:
    rows = ctx.rows("SELECT * FROM tbl_visit_request ORDER BY id")
    ctx.report.source("tbl_visit_request", len(rows))
    have = ctx.existing(VisitRequest)
    ref = {k: ctx.masters[f"tbl_master_{k}"] for k in ("visit_purpose", "floor", "accompanying_staff")}
    for r in rows:
        visitor_id = ctx.visitor_by_uuid.get(ref_key(r["visitor_uuid"]))
        if visitor_id is None:
            ctx.report.outcome("tbl_visit_request", "rejected", r["id"], "missing_visitor")
            continue
        start = t.wib_date(r["start_date"])
        end = t.wib_date(r["end_date"])
        if start is None:
            ctx.report.outcome("tbl_visit_request", "rejected", r["id"], "missing_start_date")
            continue
        if end is None or end < start:
            end = start
            ctx.report.note("tbl_visit_request", r["id"], "repaired_dates")
        purpose = t.master_ref(r["visit_purpose"], *ref["visit_purpose"])
        floor = t.master_ref(r["floor"], *ref["floor"])
        if purpose is None or floor is None:
            ctx.report.note("tbl_visit_request", r["id"], "missing_master")
        seksi = t.match_person(r["seksi_pkl"], ctx.pkl_by_name)
        if r["seksi_pkl"] and seksi is None:
            ctx.report.note("tbl_visit_request", r["id"], "seksi_unmatched")
        company_id = ctx.company(r["company"])  # may query: resolve before touching the (unflushed) visit
        visit = have.get(r["id"]) or VisitRequest(legacy_id=r["id"])
        visit.ticket_code = normalize_ticket(r["ticket_number"])
        visit.visitor_id, visit.company_id = visitor_id, company_id
        visit.purpose_id, visit.floor_id, visit.start_date, visit.end_date = purpose, floor, start, end
        visit.details = (r["details"] or "").strip()
        visit.document_number = (r["document_number"] or "").strip() or None
        visit.status = t.status(r["status"])
        visit.legacy_escort_staff_id = t.master_ref(r["accompanying_staff"], *ref["accompanying_staff"])
        visit.legacy_seksi_user_id = seksi
        if created := t.wib(r["created_at"]):
            visit.created_at = created
        ctx.db.add(visit)
        ctx.db.flush()
        ctx.db.query(VisitDevice).filter_by(visit_request_id=visit.id).delete()
        ctx.db.add_all(
            VisitDevice(visit_request_id=visit.id, device_type=d["type"], device_brand=d["brand"], purpose=d["purpose"])
            for d in t.devices(r["daftar_perangkat"])
        )
        ctx.visit_by_ticket[visit.ticket_code] = visit.id
        ctx.visit_end[visit.id] = end
        ctx.report.outcome("tbl_visit_request", "imported")


def import_attendance(ctx: Ctx) -> None:
    rows = ctx.rows("SELECT * FROM tbl_visitor_check ORDER BY id")
    ctx.report.source("tbl_visitor_check", len(rows))
    staff = ctx.masters["tbl_master_accompanying_staff"]
    linked: list[tuple[Any, int]] = []
    archive: list[tuple[Any, str]] = []
    for r in rows:
        if not r["ticket_number"]:
            archive.append((r, "no_ticket"))
        elif (visit_id := ctx.visit_by_ticket.get(normalize_ticket(r["ticket_number"]))) is None:
            archive.append((r, "orphan_ticket"))
        elif r["check_in_time"] is None:
            archive.append((r, "no_checkin"))
        else:
            linked.append((r, visit_id))

    # The new model allows one open entry per visit: the newest stays, older open rows go to the archive.
    newest_open: dict[int, int] = {}
    for r, visit_id in linked:
        if r["check_out_time"] is None:
            newest_open[visit_id] = max(newest_open.get(visit_id, 0), r["id"])
    have = ctx.existing(Attendance)
    for r, visit_id in linked:
        existing = have.get(r["id"])
        if r["check_out_time"] is None and existing is None:
            if newest_open[visit_id] != r["id"]:
                archive.append((r, "extra_open"))
                continue
            # Never-closed entries of visits that ended before cutover would sit on the desk's "inside" list.
            if ctx.visit_end[visit_id] < clock.today():
                archive.append((r, "never_checked_out"))
                continue
        a = existing or Attendance(legacy_id=r["id"])
        ctx.db.add(a)
        a.visit_request_id, a.checked_in_at = (
            visit_id,
            r["check_in_time"].replace(tzinfo=t.WIB),
        )  # non-null: filtered above
        if r["check_out_time"] is not None and r["check_out_time"] < r["check_in_time"]:
            a.checked_out_at = a.checked_in_at  # inconsistent legacy row: closed, never reopened as "inside"
            ctx.report.note("tbl_visitor_check", r["id"], "repaired_checkout")
        elif r["check_out_time"] is not None or existing is None or existing.checked_out_at is None:
            a.checked_out_at = t.wib(r["check_out_time"])  # a check-out done in the new system is kept on rerun
        a.seksi_staff_id = t.master_ref(r["accompanying_staff"], *staff)
        ctx.report.outcome("tbl_visitor_check", "imported")
    ctx.db.flush()

    kept = {a.legacy_id: a for a in ctx.db.query(LegacyAttendanceArchive)}
    for r, reason in archive:
        ref = r["visitor_uuid"]
        visitor_id = ctx.visitor_by_uuid.get(ref_key(ref))
        if visitor_id is None and (ref or "").strip().isdigit():  # old-system rows used the NIK itself as the ref
            visitor_id = ctx.visitor_by_number.get(ref.strip())
        row = kept.get(r["id"]) or LegacyAttendanceArchive(legacy_id=r["id"])
        ctx.db.add(row)
        row.visitor_id, row.visitor_ref, row.ticket = visitor_id, ref, r["ticket_number"]
        row.company, row.purpose, row.escort = r["company"], r["visit_purpose"], r["accompanying_staff"]
        row.checked_in_at, row.checked_out_at, row.reason = (
            t.wib(r["check_in_time"]),
            t.wib(r["check_out_time"]),
            reason,
        )
        ctx.report.outcome("tbl_visitor_check", "archived", r["id"], reason)
    ctx.db.flush()


def import_audit(ctx: Ctx) -> None:
    rows = ctx.rows("SELECT * FROM tbl_user_log ORDER BY id")
    ctx.report.source("tbl_user_log", len(rows))
    values = [
        {
            "legacy_id": r["id"],
            "occurred_at": t.wib(r["timestamps"] or r["created_at"]),
            "actor_user_id": ctx.users_by_username.get((r["username"] or "").lower()),
            "actor_name": (r["username"] or "unknown")[:150],
            "action": (r["activity"] or "UNKNOWN")[:30],
            "entity_type": f"legacy:{r['environment'] or 'unknown'}"[:50],
            "description": r["description"],
        }
        for r in rows
    ]
    # Insert-only: audit history is never rewritten, not even by a rerun of the import.
    for i in range(0, len(values), 1000):
        ctx.db.execute(
            insert(AuditEvent).values(values[i : i + 1000]).on_conflict_do_nothing(index_elements=["legacy_id"])
        )
    for _ in rows:
        ctx.report.outcome("tbl_user_log", "imported")


def png_size(data: bytes) -> tuple[int | None, int | None]:
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
        return None, None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def import_documents(ctx: Ctx) -> None:
    if ctx.media_src is None:
        return
    rows = ctx.rows("SELECT id, uuid, picture, identity_card FROM tbl_visitor ORDER BY id")
    known = {(d.visitor_id, d.sha256): d.storage_key for d in ctx.db.query(VisitorDocument)}
    for r in rows:
        for column, kind in (("picture", "FACE_PHOTO"), ("identity_card", "ID_CARD")):
            ref = t.image_ref(r[column])
            if ref is None:
                continue
            ctx.report.source("images", 1)
            if isinstance(ref, str):
                ctx.report.outcome("images", "rejected", r["id"], ref)
                continue
            path = ctx.media_src / ref[0] / ref[1] / ref[2]
            visitor_id = ctx.visitor_by_uuid.get(ref_key(r["uuid"]))
            if visitor_id is None or not path.is_file():
                ctx.report.outcome("images", "rejected", r["id"], "missing_file")
                continue
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            key = known.get((visitor_id, digest))  # set when imported before (rerun) or by a merged duplicate
            if key is None:
                width, height = png_size(data)
                doc = VisitorDocument(
                    visitor_id=visitor_id,
                    document_type=kind,
                    source="LEGACY",
                    sha256=digest,
                    mime="image/png",
                    width=width,
                    height=height,
                    storage_key=f"pending/{uuid.uuid4()}",
                )
                ctx.db.add(doc)
                ctx.db.flush()
                key = doc.storage_key = f"visitors/{visitor_id}/{kind.lower()}/{doc.id}.png"
                known[(visitor_id, digest)] = key
            ctx.copies.append((path, key))  # copy_media skips files already in place
            ctx.report.outcome("images", "imported")
    ctx.db.flush()


# What the owner called the transaction data of the new server (2026-12-31): visitors and everything hung on them,
# the audit log (it holds the Kartu Visitor lookups too) and companies. Users, roles, kiosks, masters, API keys,
# settings and the ops logs stay. One TRUNCATE: PostgreSQL refuses it if a table outside this list points into it.
CLEARED = (
    "attendance",
    "visit_device",
    "legacy_attendance_archive",
    "visitor_document",
    "pending_document",
    "api_upload",
    "visit_request",
    "visitor",
    "company",
    "audit_event",
)


def clear_transactions(db: Session) -> list[str]:
    """Empties CLEARED inside the caller's transaction. Returns the media keys whose files to delete after commit."""
    keys = [
        k
        for (k,) in db.execute(
            text(
                "SELECT storage_key FROM visitor_document UNION SELECT storage_key FROM pending_document"
                " UNION SELECT storage_key FROM api_upload"
            )
        )
    ]
    db.execute(text("TRUNCATE " + ", ".join(CLEARED)))
    return keys


STEPS = [
    import_users,
    import_masters,
    import_visitors,
    import_visits,
    import_attendance,
    import_audit,
    import_documents,
]


def import_all(src: Engine, db: Session, report: Report, media_src: Path | None = None) -> Ctx:
    seed_defaults(db)
    ctx = Ctx(src, db, report, media_src=media_src)
    for step in STEPS:
        step(ctx)
    return ctx
