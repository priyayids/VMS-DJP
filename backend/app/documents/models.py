from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps

PENDING_TTL = timedelta(hours=1)


class PendingDocument(Timestamps, Base):
    """An ID image read at the kiosk but not yet attached to a visit. Single use, bound to its kiosk, expires in 1 h."""

    __tablename__ = "pending_document"
    __table_args__ = (
        CheckConstraint("source IN ('SCANNER', 'CAMERA', 'BUILDING')", name="ck_pending_document_source"),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    kiosk_id: Mapped[int] = mapped_column(ForeignKey("kiosk_device.id"))
    id_type_id: Mapped[int] = mapped_column(ForeignKey("id_type.id"))
    source: Mapped[str] = mapped_column(String(10))
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(255))
    width: Mapped[int | None]
    height: Mapped[int | None]
    ocr: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
