from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Index, String, func, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column, object_session

from app.core.db import Base, Timestamps

DOC_KINDS = ("ID_CARD", "FACE_PHOTO")
DOC_SOURCES = (
    "SCANNER",
    "CAMERA",
    "LEGACY",
    "MANUAL",
    "UPLOAD",
    "BUILDING",
)  # UPLOAD: employee registration; BUILDING: building-floor VMS


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


class Company(Timestamps, Base):
    __tablename__ = "company"
    __table_args__ = (
        Index("ix_company_name_trgm", "name", postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"}),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255), unique=True)


class IdType(Base):
    """Identity types, referenced by id everywhere. `code` is for the program only (number rules, card reading, the
    kiosk's own texts) and is never sent by the APIs, except to the kiosk in /kiosk/options. Seeded by migration
    0012; there is no admin screen: a new type would need its own rule and card reader in code."""

    __tablename__ = "id_type"
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(50))
    sort_order: Mapped[int] = mapped_column(default=0)


def id_type_codes(db: Session) -> dict[int, str]:
    """id → code, read once per session (the table only changes by migration)."""
    if "id_type_codes" not in db.info:
        db.info["id_type_codes"] = {i: c for i, c in db.execute(select(IdType.id, IdType.code))}
    return db.info["id_type_codes"]


def id_type_id(db: Session, code: str) -> int:
    return next(i for i, c in id_type_codes(db).items() if c == code)


class Visitor(Timestamps, Base):
    __tablename__ = "visitor"
    __table_args__ = (
        Index(
            "uq_visitor_live_id",
            "id_type_id",
            "id_number",
            unique=True,
            postgresql_where=text("id_number IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index("ix_visitor_id_number", "id_number"),
        Index("ix_visitor_name_trgm", "name", postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"}),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    id_type_id: Mapped[int] = mapped_column(ForeignKey("id_type.id"))
    id_number: Mapped[str | None] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(255))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("company.id"), index=True)
    needs_review: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    legacy_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)

    @property
    def id_type(self) -> str:
        """The type's code, for the number rules and masking (never sent by the APIs)."""
        db = object_session(self)
        assert db is not None, "visitor must belong to a session"
        return id_type_codes(db)[self.id_type_id]


class VisitorDocument(Timestamps, Base):
    __tablename__ = "visitor_document"
    __table_args__ = (
        CheckConstraint(_in("document_type", DOC_KINDS), name="ck_visitor_document_document_type"),
        CheckConstraint(_in("source", DOC_SOURCES), name="ck_visitor_document_source"),
        Index("ix_visitor_document_visitor", "visitor_id", "document_type", text("captured_at DESC")),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    visitor_id: Mapped[int] = mapped_column(ForeignKey("visitor.id"))
    visit_request_id: Mapped[int | None] = mapped_column(ForeignKey("visit_request.id"), index=True)
    document_type: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20))
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    mime: Mapped[str] = mapped_column(String(50))
    width: Mapped[int | None]
    height: Mapped[int | None]
    ocr: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    legacy_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
