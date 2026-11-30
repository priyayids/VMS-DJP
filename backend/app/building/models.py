from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps
from app.users import models as _users  # noqa: F401  # updated_by_id's table, for code that loads only this model


class BuildingSetting(Timestamps, Base):
    """Kartu Visitor settings from the admin page (Pengguna & Role → Kartu Visitor): one row, used only while .env
    sets no building database (app/building/config.py). Passwords and the SFTP key are Fernet tokens under
    VMS_SETTINGS_KEY, never plain text."""

    __tablename__ = "building_setting"
    __table_args__ = (CheckConstraint("id = 1", name="ck_building_setting_single_row"),)
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    db_host: Mapped[str | None] = mapped_column(String(255))
    db_port: Mapped[int | None]
    db_name: Mapped[str | None] = mapped_column(String(64))
    db_user: Mapped[str | None] = mapped_column(String(64))
    db_password: Mapped[str | None] = mapped_column(Text)  # encrypted
    area_code: Mapped[str | None] = mapped_column(String(32))
    instansi_code: Mapped[str | None] = mapped_column(String(32))
    badge_prefix: Mapped[str | None] = mapped_column(String(10))
    media_mode: Mapped[str | None] = mapped_column(String(10))
    media_url: Mapped[str | None] = mapped_column(String(255))
    media_dir: Mapped[str | None] = mapped_column(String(255))
    sftp_host: Mapped[str | None] = mapped_column(String(255))
    sftp_port: Mapped[int | None]
    sftp_user: Mapped[str | None] = mapped_column(String(64))
    sftp_password: Mapped[str | None] = mapped_column(Text)  # encrypted
    sftp_key: Mapped[str | None] = mapped_column(Text)  # encrypted private key text
    sftp_dir: Mapped[str | None] = mapped_column(String(255))
    sftp_host_key: Mapped[str | None] = mapped_column(String(100))
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"))
