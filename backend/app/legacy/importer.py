"""Legacy MySQL -> new schema. Runs inside the caller's transaction; the caller commits (or rolls back) once."""

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.cli import seed_defaults
from app.core.db import Base
from app.core.normalize import normalize_id_number, normalize_phone
from app.legacy import transform as t
from app.legacy.report import Report
from app.masters.models import DeviceBrand, DeviceType, EscortStaff, Floor, VisitPurpose
from app.rbac.models import Role
from app.visitors.models import Visitor
from app.visitors.router import resolve_company
from app.visitors.validation import clean_id_number

ROLES = {"Super Administrator": "SUPER_ADMIN", "Seksi PKL": "SEKSI_PKL", "Security": "SECURITY"}
MASTERS = {  # legacy table -> (model, name column, description column)
    "tbl_master_floor": (Floor, "floor", "description"),
    "tbl_master_visit_purpose": (VisitPurpose, "visit_purpose", None),
    "tbl_master_accompanying_staff": (EscortStaff, "staff_name", None),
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
    for r in rows:
        code = ROLES.get((r["usergroup"] or "").strip())
        if code is None:
            ctx.report.outcome("tbl_user", "rejected", r["id"], "unknown_usergroup")
            continue
        user = have.get(r["id"])
        if user is None:
            user = AppUser(legacy_id=r["id"])
            ctx.db.add(user)
        # Legacy bcrypt hashes are kept; login upgrades them to argon2 (auth.security.needs_rehash).
        user.username, user.name = r["username"].strip(), " ".join(r["name"].split())
        user.password_hash, user.role_id = r["password"], roles[code]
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
        by_uuid, by_id = {}, {}
        for r in rows:
            item = have.get(r["id"]) or model(legacy_id=r["id"])
            item.name = " ".join((r[name_col] or f"(tanpa nama {r['id']})").split())
            item.description = r[desc_col] if desc_col else None
            ctx.db.add(item)
            ctx.db.flush()
            by_uuid[r["uuid"]], by_id[r["id"]] = item.id, item.id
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
        kind = t.id_type(survivor["identity_type"])
        number = key[1] if isinstance(key, tuple) else None
        visitor = have.get(survivor["id"])
        if visitor is None and number:  # adopt a visitor registered in the new system with the same ID
            visitor = ctx.db.query(Visitor).filter_by(id_type=kind, id_number=number, deleted_at=None).one_or_none()
        if visitor is None:
            visitor = Visitor()
            ctx.db.add(visitor)
        try:
            valid = bool(number) and clean_id_number(kind, number) == number
        except ValueError:
            valid = False
        visitor.legacy_id, visitor.id_type, visitor.id_number = survivor["id"], kind, number
        visitor.name = " ".join((survivor["name"] or "(tanpa nama)").split())[:150]
        visitor.phone = normalize_phone(survivor["phone_number"] or "") or None
        visitor.email = (survivor["email"] or "").strip() or None
        visitor.company_id = ctx.company(survivor["company"])
        visitor.needs_review = not valid
        ctx.db.flush()
        if not valid:
            ctx.report.note("tbl_visitor", survivor["id"], "needs_review_id")
        for r in members:
            ctx.visitor_by_uuid[r["uuid"]] = visitor.id
            ctx.report.outcome("tbl_visitor", "imported" if r is survivor else "merged",
                               r["id"], None if r is survivor else "duplicate_id")
        if number:
            ctx.visitor_by_number[number] = visitor.id


STEPS = [import_users, import_masters, import_visitors]


def import_all(src: Engine, db: Session, report: Report) -> Ctx:
    seed_defaults(db)
    ctx = Ctx(src, db, report)
    for step in STEPS:
        step(ctx)
    return ctx
