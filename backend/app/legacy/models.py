from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Identity, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps


class LegacyAttendanceArchive(Timestamps, Base):
    """Legacy entry rows the new model can't link to a visit (old system, orphan tickets...). Kept, never dropped."""

    __tablename__ = "legacy_attendance_archive"
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    legacy_id: Mapped[int] = mapped_column(unique=True)
    visitor_id: Mapped[int | None] = mapped_column(ForeignKey("visitor.id"), index=True)
    visitor_ref: Mapped[str | None] = mapped_column(String(255))
    ticket: Mapped[str | None] = mapped_column(String(50))
    company: Mapped[str | None] = mapped_column(String(255))
    purpose: Mapped[str | None] = mapped_column(String(255))
    escort: Mapped[str | None] = mapped_column(String(255))
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text)
