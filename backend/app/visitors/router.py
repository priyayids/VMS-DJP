import re
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, object_session

from app.audit.service import record
from app.auth.deps import Staff, current_staff, kiosk_or_staff
from app.core.db import get_db
from app.core.normalize import mask_id, normalize_company
from app.core.paging import Page, Paging, paging
from app.rbac.deps import require
from app.visitors import validation
from app.visitors.id_types import IdTypeOut, clean_number, id_type_name, id_type_out, id_types
from app.visitors.models import Company, Visitor, id_type_id
from app.visits.models import VisitRequest

router = APIRouter(prefix="/visitors", tags=["visitors"])
companies_router = APIRouter(prefix="/companies", tags=["visitors"])


def resolve_company(db: Session, name: str) -> Company:
    """Get-or-create by normalized name; the first spelling seen stays the display name."""
    key = normalize_company(name)
    company = db.query(Company).filter_by(normalized_name=key).one_or_none()
    if company is None:
        company = Company(name=" ".join(name.split()), normalized_name=key)
        db.add(company)
        db.flush()
    return company


class CompanyOut(BaseModel):
    id: int
    name: str


class VisitBrief(BaseModel):
    id: int
    ticket_code: str
    start_date: date
    end_date: date
    status: str


class Review(BaseModel):
    """Why a visitor is flagged: which field, what is wrong with it, and the format it should have."""

    field: Literal["id_number", "name"]
    problem: str
    expected: str | None


_ID_NAME = {"KTP": "KTP", "SIM": "SIM", "NIP": "NIP", "PASPOR": "paspor", "LAINNYA": "identitas lain"}


def _id_valid(id_type: str, number: str | None) -> bool:
    try:
        return bool(number) and validation.clean_id_number(id_type, number) == number
    except ValueError:
        return False


def review_of(v: Visitor) -> Review | None:
    if not v.needs_review:
        return None
    if _id_valid(v.id_type, v.id_number):  # the number is fine, so the kiosk flagged a different name on it
        return Review(
            field="name",
            problem="Nama yang diketik di kiosk berbeda dengan nama yang tersimpan untuk nomor identitas ini. "
            "Pastikan keduanya orang yang sama, lalu simpan nama yang benar.",
            expected=None,
        )
    kind, n = _ID_NAME[v.id_type], v.id_number or ""
    if not n:
        problem = f"Nomor {kind} kosong; data dari sistem lama tidak menyimpan nomornya."
    elif v.id_type == "KTP" and len(n) == 18 and n.isdigit():
        problem = "Tercatat sebagai KTP, tetapi nomornya 18 digit: kemungkinan ini NIP pegawai, bukan NIK."
    elif n.isdigit():
        problem = f"Nomor {kind} tercatat {len(n)} digit."
    else:
        problem = f"Nomor {kind} berisi karakter yang tidak sesuai format ({len(n)} karakter)."
    return Review(field="id_number", problem=problem, expected=validation.ID_FORMAT[v.id_type])


class VisitorOut(BaseModel):
    id: int
    id_type_id: int
    id_type_name: str
    id_number_masked: str
    name: str
    phone: str | None
    email: str | None
    company: CompanyOut | None
    needs_review: bool
    review: Review | None
    visit_count: int
    last_visit_at: datetime | None


class VisitorDetail(VisitorOut):
    visits: list[VisitBrief]


class VisitorEdit(BaseModel):
    name: str
    # Blank = none: records imported from the old system often have no contact data or company, and staff must still
    # be able to fix their name or ID number. The kiosk keeps requiring them for new registrations.
    phone: str | None = None
    email: str | None = None
    company_name: str | None = Field(default=None, max_length=255)
    id_type_id: int | None = None  # omitted: keep the current ID (editing contact data needs no NIK access)
    id_number: str | None = None

    _blank = field_validator("phone", "email", "company_name", mode="before")(
        lambda cls, v: v.strip() or None if isinstance(v, str) else v
    )
    _name = field_validator("name")(lambda cls, v: validation.clean_name(v))
    _phone = field_validator("phone")(lambda cls, v: v and validation.clean_phone(v))
    _email = field_validator("email")(lambda cls, v: v and validation.clean_email(v))

    @model_validator(mode="after")
    def id_number_with_type(self) -> "VisitorEdit":  # the number itself is checked against its type in edit_visitor
        if (self.id_type_id is None) != (self.id_number is None):
            raise ValueError("id_type_id and id_number go together")
        return self


_stats = (
    select(VisitRequest.visitor_id, func.count().label("n"), func.max(VisitRequest.created_at).label("last"))
    .group_by(VisitRequest.visitor_id)
    .subquery()
)


def visitor_out(db: Session, v: Visitor, n: int | None = None, last: datetime | None = None) -> VisitorOut:
    company = db.get(Company, v.company_id) if v.company_id else None
    return VisitorOut(
        id=v.id,
        id_type_id=v.id_type_id,
        id_type_name=id_type_name(db, v.id_type_id),
        id_number_masked=mask_id(v.id_number),
        name=v.name,
        phone=v.phone,
        email=v.email,
        company=CompanyOut(id=company.id, name=company.name) if company else None,
        needs_review=v.needs_review,
        review=review_of(v),
        visit_count=n or 0,
        last_visit_at=last,
    )


class PersonHit(BaseModel):
    """A visitor as the public kiosk may show it: never the full ID number or contact data."""

    id: int
    name: str
    id_type_id: int
    id_type_name: str
    id_number_masked: str
    company: str | None


PEOPLE_LIMIT = 8


def search_people(db: Session, q: str) -> list[PersonHit]:
    """Kiosk pendamping picker: part of a name (3+ characters), or a complete ID number. A partial ID number finds
    nothing, so the kiosk cannot be used to fish through NIKs."""
    term = q.strip()
    name_part = re.sub(r"[%_\\]", "", term).strip()  # no LIKE wildcards from a public screen
    full_id = re.sub(r"\s", "", term).upper()
    match = Visitor.id_number == full_id
    if len(name_part) >= 3:  # what is left after removing wildcards: "%%%" must not match everyone
        match = or_(match, Visitor.name.ilike(f"%{name_part}%"))
    stmt = (
        select(Visitor, Company.name)
        .outerjoin(Company, Company.id == Visitor.company_id)
        .outerjoin(_stats, _stats.c.visitor_id == Visitor.id)
        .where(Visitor.deleted_at.is_(None), match)
        .order_by(_stats.c.last.desc().nulls_last(), Visitor.name)
        .limit(PEOPLE_LIMIT)
    )
    return [person_hit(v, company) for v, company in db.execute(stmt)]


def person_hit(v: Visitor, company: str | None) -> PersonHit:
    db = object_session(v)
    assert db is not None
    return PersonHit(
        id=v.id,
        name=v.name,
        id_type_id=v.id_type_id,
        id_type_name=id_type_name(db, v.id_type_id),
        id_number_masked=mask_id(v.id_number),
        company=company,
    )


NIK_CARDS = ("KTP", "SIM")  # since 2024 a renewed SIM carries the holder's NIK: one person, one visitor


def find_visitor(db: Session, id_type: str, id_number: str, lock: bool = False) -> Visitor | None:
    """The live visitor with this number; KTP and SIM match each other (prefer the same card type)."""
    types = [id_type_id(db, c) for c in (NIK_CARDS if id_type in NIK_CARDS else (id_type,))]
    q = (
        db.query(Visitor)
        .filter(Visitor.id_type_id.in_(types), Visitor.id_number == id_number, Visitor.deleted_at.is_(None))
        .order_by(Visitor.id_type_id != id_type_id(db, id_type), Visitor.updated_at.desc())
    )
    return (q.with_for_update() if lock else q).first()


def get_visitor(db: Session, visitor_id: int) -> Visitor:
    v = db.get(Visitor, visitor_id)
    if v is None or v.deleted_at is not None:
        raise HTTPException(404, "not_found")
    return v


@router.get("", dependencies=[Depends(current_staff)])
def list_visitors(
    q: str | None = None, page: Paging = Depends(paging), db: Session = Depends(get_db)
) -> Page[VisitorOut]:
    stmt = (
        select(Visitor, _stats.c.n, _stats.c.last)
        .outerjoin(_stats, _stats.c.visitor_id == Visitor.id)
        .outerjoin(Company, Company.id == Visitor.company_id)
        .where(Visitor.deleted_at.is_(None))
    )
    if q and q.strip():
        term = q.strip()
        digits = "".join(c for c in term if c.isalnum()).upper()
        stmt = stmt.where(
            or_(Visitor.name.ilike(f"%{term}%"), Company.name.ilike(f"%{term}%"), Visitor.id_number == digits)
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(_stats.c.last.desc().nulls_last(), Visitor.name).limit(page.limit).offset(page.offset)
    )
    return Page(items=[visitor_out(db, v, n, last) for v, n, last in rows], total=total)


@router.get("/{visitor_id}", dependencies=[Depends(current_staff)])
def visitor_detail(visitor_id: int, db: Session = Depends(get_db)) -> VisitorDetail:
    v = get_visitor(db, visitor_id)
    visits = db.query(VisitRequest).filter_by(visitor_id=v.id).order_by(VisitRequest.created_at.desc()).all()
    base = visitor_out(db, v, len(visits), visits[0].created_at if visits else None)
    return VisitorDetail(
        **base.model_dump(), visits=[VisitBrief.model_validate(x, from_attributes=True) for x in visits]
    )


@router.get("/{visitor_id}/id-number")
def reveal_id_number(
    visitor_id: int, staff: Staff = Depends(current_staff), db: Session = Depends(get_db)
) -> dict[str, str | None]:
    """Full ID number for any staff (owner's ruling 2026-12-31); every load is logged."""
    v = get_visitor(db, visitor_id)
    record(db, action="VIEW_ID", entity_type="visitor", entity_id=v.id, staff=staff)
    db.commit()
    return {"id_number": v.id_number}


@router.put("/{visitor_id}")
def edit_visitor(
    visitor_id: int, body: VisitorEdit, staff: Staff = Depends(require("visitor.edit")), db: Session = Depends(get_db)
) -> VisitorOut:
    v = get_visitor(db, visitor_id)
    if body.id_type_id is not None and body.id_number is not None:
        type_id, id_number = body.id_type_id, clean_number(db, body.id_type_id, body.id_number)[1]
    else:
        type_id, id_number = v.id_type_id, v.id_number
    clash = (
        db.query(Visitor)
        .filter(
            Visitor.id != v.id,
            Visitor.id_type_id == type_id,
            Visitor.id_number == id_number,
            Visitor.deleted_at.is_(None),
        )
        .first()
    )
    if clash:
        raise HTTPException(409, "visitor_exists")
    new = {
        "name": body.name,
        "phone": body.phone,
        "email": body.email,
        "id_type_id": type_id,
        "id_number": id_number,
        "company_id": resolve_company(db, body.company_name).id if body.company_name else None,
    }
    changed = [f for f, val in new.items() if getattr(v, f) != val]
    for f, val in new.items():
        setattr(v, f, val)
    # A staff edit settles a name question; a number that still breaks its rule stays flagged.
    v.needs_review = not _id_valid(v.id_type, v.id_number)
    # Field names only: the audit log must not become a second copy of personal data.
    record(db, action="UPDATE", entity_type="visitor", entity_id=v.id, staff=staff, detail={"changed": changed})
    db.commit()
    return visitor_out(db, v)


@companies_router.get("", dependencies=[Depends(kiosk_or_staff)])
def companies(q: str = Query(min_length=2, max_length=100), db: Session = Depends(get_db)) -> list[CompanyOut]:
    score = func.word_similarity(q, Company.name)
    rows = (
        db.query(Company)
        .filter(or_(Company.name.ilike(f"%{q}%"), score > 0.4))
        .order_by(score.desc(), Company.name)
        .limit(10)
    )
    return [CompanyOut(id=c.id, name=c.name) for c in rows]


id_types_router = APIRouter(prefix="/id-types", tags=["visitors"])


@id_types_router.get("", dependencies=[Depends(current_staff)])
def list_id_types(db: Session = Depends(get_db)) -> list[IdTypeOut]:
    """Identity types with their number rules, for the admin's forms (Daftarkan Tamu, visitor edit)."""
    return [id_type_out(t) for t in id_types(db)]
