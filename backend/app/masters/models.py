from sqlalchemy import BigInteger, Identity, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps


class MasterItem(Timestamps):
    """Shared shape of every master list. Items are deactivated, never deleted, so history keeps its labels."""

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(default=True)
    sort_order: Mapped[int] = mapped_column(default=0)
    legacy_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)


class Floor(MasterItem, Base):
    __tablename__ = "floor"


class VisitPurpose(MasterItem, Base):
    __tablename__ = "visit_purpose"


class EscortStaff(MasterItem, Base):
    __tablename__ = "escort_staff"


class DeviceType(MasterItem, Base):
    __tablename__ = "device_type"


class DeviceBrand(MasterItem, Base):
    __tablename__ = "device_brand"
