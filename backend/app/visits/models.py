from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Identity, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps
from app.visitors.models import _in

STATUSES = ("PENDING", "APPROVED", "REJECTED", "CANCELLED")
ENTRY_MODES = (
    "SCAN",
    "CAMERA",
    "MANUAL",
    "STAFF",
    "API",
    "BUILDING",
)  # STAFF: an employee in the admin; API: integration; BUILDING: Kartu Visitor


class VisitRequest(Timestamps, Base):
    __tablename__ = "visit_request"
    __table_args__ = (
        CheckConstraint(_in("status", STATUSES), name="ck_visit_request_status"),
        CheckConstraint(f"entry_mode IS NULL OR {_in('entry_mode', ENTRY_MODES)}", name="ck_visit_request_entry_mode"),
        CheckConstraint("end_date >= start_date", name="ck_visit_request_dates"),
        Index("ix_visit_request_status_start", "status", "start_date"),
        Index("ix_visit_request_visitor_created", "visitor_id", text("created_at DESC")),
        Index("ix_visit_request_dates", "start_date", "end_date"),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    ticket_code: Mapped[str] = mapped_column(String(20), unique=True)
    visitor_id: Mapped[int] = mapped_column(ForeignKey("visitor.id"))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("company.id"), index=True)
    purpose_id: Mapped[int | None] = mapped_column(ForeignKey("visit_purpose.id"))
    floor_id: Mapped[int | None] = mapped_column(ForeignKey("floor.id"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    details: Mapped[str] = mapped_column(Text, default="")
    document_number: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="PENDING")
    decided_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reject_reason: Mapped[str | None] = mapped_column(Text)
    legacy_escort_staff_id: Mapped[int | None] = mapped_column(ForeignKey("seksi_staff.id"))  # old visits' pendamping
    legacy_seksi_user_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"))  # old visits' Seksi PERKASA
    # Kiosk since 2026-11: the pendamping is a person from visitor data; Seksi PERKASA comes from Master Data.
    escort_visitor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("visitor.id"), index=True)
    seksi_staff_id: Mapped[int | None] = mapped_column(ForeignKey("seksi_staff.id"))
    kiosk_id: Mapped[int | None] = mapped_column(ForeignKey("kiosk_device.id"), index=True)
    api_key_id: Mapped[int | None] = mapped_column(ForeignKey("api_key.id"), index=True)  # entry_mode API
    registered_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_user.id"), index=True
    )  # the employee, for STAFF visits
    entry_mode: Mapped[str | None] = mapped_column(String(10))
    legacy_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)


class VisitDevice(Timestamps, Base):
    __tablename__ = "visit_device"
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    visit_request_id: Mapped[int] = mapped_column(ForeignKey("visit_request.id", ondelete="CASCADE"), index=True)
    device_type: Mapped[str] = mapped_column(String(100))
    device_brand: Mapped[str] = mapped_column(String(100))
    purpose: Mapped[str] = mapped_column(String(255))


class Attendance(Timestamps, Base):
    __tablename__ = "attendance"
    __table_args__ = (
        # At most one open entry per visit: the database, not the UI, prevents a double check-in.
        Index("uq_attendance_open", "visit_request_id", unique=True, postgresql_where=text("checked_out_at IS NULL")),
        Index("ix_attendance_checked_in_at", "checked_in_at"),
        Index("ix_attendance_visit", "visit_request_id"),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    visit_request_id: Mapped[int] = mapped_column(ForeignKey("visit_request.id"))
    checked_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    checked_in_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"))
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_out_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"))
    seksi_staff_id: Mapped[int | None] = mapped_column(ForeignKey("seksi_staff.id"))  # picked at check-in
    legacy_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
