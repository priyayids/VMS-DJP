from sqlalchemy import BigInteger, Identity, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps


class MasterItem(Timestamps):
    """Shared shape of every master list. Deleting only clears `active`, so visits and reports keep their labels."""

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(default=True)  # False = deleted
    sort_order: Mapped[int] = mapped_column(default=0)
    legacy_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)


class Floor(MasterItem, Base):
    __tablename__ = "floor"


class VisitPurpose(MasterItem, Base):
    __tablename__ = "visit_purpose"


class EscortStaff(MasterItem, Base):
    """Master Data "Seksi PERKASA": the staff the kiosk offers as Seksi PERKASA and the desk picks at check-in."""

    __tablename__ = "escort_staff"


class DeviceType(MasterItem, Base):
    __tablename__ = "device_type"


class DeviceBrand(MasterItem, Base):
    __tablename__ = "device_brand"
