from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Index, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps

ID_TYPES = ("KTP", "SIM", "NIP", "PASPOR", "LAINNYA")
DOC_KINDS = ("ID_CARD", "FACE_PHOTO")
DOC_SOURCES = ("SCANNER", "CAMERA", "LEGACY", "MANUAL")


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


class Visitor(Timestamps, Base):
    __tablename__ = "visitor"
    __table_args__ = (
        CheckConstraint(_in("id_type", ID_TYPES), name="ck_visitor_id_type"),
        Index(
            "uq_visitor_live_id",
            "id_type",
            "id_number",
            unique=True,
            postgresql_where=text("id_number IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index("ix_visitor_id_number", "id_number"),
        Index("ix_visitor_name_trgm", "name", postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"}),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    id_type: Mapped[str] = mapped_column(String(10))
    id_number: Mapped[str | None] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(255))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("company.id"))
    needs_review: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    legacy_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)


class VisitorDocument(Timestamps, Base):
    __tablename__ = "visitor_document"
    __table_args__ = (
        CheckConstraint(_in("kind", DOC_KINDS), name="ck_visitor_document_kind"),
        CheckConstraint(_in("source", DOC_SOURCES), name="ck_visitor_document_source"),
        Index("ix_visitor_document_visitor", "visitor_id", "kind", text("captured_at DESC")),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    visitor_id: Mapped[int] = mapped_column(ForeignKey("visitor.id"))
    visit_request_id: Mapped[int | None] = mapped_column(ForeignKey("visit_request.id"))
    kind: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20))
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    mime: Mapped[str] = mapped_column(String(50))
    width: Mapped[int | None]
    height: Mapped[int | None]
    ocr: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    legacy_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
