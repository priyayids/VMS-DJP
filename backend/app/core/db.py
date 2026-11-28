from collections.abc import Iterator
from datetime import datetime
from functools import lru_cache

from sqlalchemy import BigInteger, DateTime, Engine, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    # Every integer column (ids, foreign keys) is bigint: changing that after the legacy import would mean
    # rewriting every key on live data.
    type_annotation_map = {int: BigInteger}


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


@lru_cache
def get_engine() -> Engine:
    from app.core.config import get_settings

    # hide_parameters: database errors (and so logs and tracebacks) never carry the values of a query: NIK, names.
    return create_engine(
        get_settings().database_url, pool_pre_ping=True, hide_parameters=True, connect_args={"connect_timeout": 5}
    )


def get_db() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
