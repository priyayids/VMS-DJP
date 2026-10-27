from datetime import datetime

from sqlalchemy import DateTime, Identity, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps


class KioskDevice(Timestamps, Base):
    __tablename__ = "kiosk_device"
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    active: Mapped[bool] = mapped_column(default=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
