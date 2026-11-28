"""Operations data for the maintenance reports: an hourly health check and every server error, kept
OPS_RETENTION_DAYS (12 months), then purged by the health loop."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Identity, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class HealthCheck(Base):
    """One row per hour the API was up; a missing hour is downtime in the availability figure."""

    __tablename__ = "health_check"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, unique=True)
    app_version: Mapped[str] = mapped_column(String(20))
    schema_revision: Mapped[str | None] = mapped_column(String(32))
    database_bytes: Mapped[int] = mapped_column(BigInteger)
    disk_total_bytes: Mapped[int] = mapped_column(BigInteger)  # the volume holding ID images and photos
    disk_free_bytes: Mapped[int] = mapped_column(BigInteger)
    kiosks_active: Mapped[int] = mapped_column(Integer)  # kiosks seen by the server in the past hour


class ServerError(Base):
    """A request that ended in a server error (5xx). The traceback goes to the container log only."""

    __tablename__ = "server_error"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    request_id: Mapped[str] = mapped_column(String(64))
    method: Mapped[str] = mapped_column(String(10))
    path: Mapped[str] = mapped_column(String(300))  # no query string: searches carry names and ID numbers
    status_code: Mapped[int] = mapped_column(Integer)
    error_type: Mapped[str] = mapped_column(String(100))
    message: Mapped[str | None] = mapped_column(Text)  # first line only, at most 300 characters
