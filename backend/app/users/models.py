from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps


class AppUser(Timestamps, Base):
    __tablename__ = "app_user"
    # Unique among live accounts only: a deleted account keeps its username, a new one may reuse it.
    __table_args__ = (
        Index("uq_app_user_username", text("lower(username)"), unique=True, postgresql_where=text("active")),
    )
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    username: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(150))
    password_hash: Mapped[str] = mapped_column(String(255))
    role_id: Mapped[int] = mapped_column(ForeignKey("role.id"))
    active: Mapped[bool] = mapped_column(default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Tokens issued before this are rejected, so a password reset ends every open session.
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    photo_key: Mapped[str | None] = mapped_column(String(255))  # media key of the profile photo (256 px JPEG)
    legacy_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
