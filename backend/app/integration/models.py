from datetime import datetime, timedelta

from sqlalchemy import DateTime, ForeignKey, Identity, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps


class ApiKey(Timestamps, Base):
    """A key of another system (the building-floor VMS) for /api/integration/* only. Only the token's hash is stored."""

    __tablename__ = "api_key"
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    active: Mapped[bool] = mapped_column(default=True)
    allowed_ips: Mapped[str | None] = mapped_column(String(500))  # comma-separated IPs / CIDR ranges; None = any
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


UPLOAD_TTL = timedelta(hours=1)  # how long an upload id stays usable


class ApiUpload(Base):
    """An image another system uploaded (POST /uploads), waiting to be referenced by a visit: single use, for the
    key that uploaded it, for UPLOAD_TTL. The file sits under pending/ until a visit claims it."""

    __tablename__ = "api_upload"
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    token: Mapped[str] = mapped_column(String(40), unique=True)  # "upl_…", what the client sends back
    api_key_id: Mapped[int] = mapped_column(ForeignKey("api_key.id"), index=True)
    storage_key: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    width: Mapped[int]
    height: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
