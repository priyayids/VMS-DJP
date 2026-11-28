"""Hourly health check and server-error capture, the raw data of the maintenance report (docs/operations.md)."""

import asyncio
import logging
import shutil
from datetime import timedelta

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.core.db import get_engine
from app.core.schema_guard import current_revision
from app.kiosk.models import KioskDevice
from app.ops.models import HealthCheck, ServerError

CHECK_INTERVAL = timedelta(minutes=5)  # each run writes at most one row per hour
_LOCK = 72_410_002  # one worker per run, as in documents/cleanup.py
log = logging.getLogger("vms.health")


def check_now(db: Session) -> bool:
    """Writes this hour's health check unless one exists, and purges rows past retention. False when another
    worker holds the lock or the hour is already recorded."""
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK}):
        return False
    settings = get_settings()
    now = clock.now()
    hour = now.replace(minute=0, second=0, microsecond=0)
    cutoff = now - timedelta(days=settings.ops_retention_days)
    db.execute(delete(HealthCheck).where(HealthCheck.checked_at < cutoff))
    db.execute(delete(ServerError).where(ServerError.occurred_at < cutoff))
    if db.scalar(select(HealthCheck.id).where(HealthCheck.checked_at == hour)):
        db.commit()
        return False
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(settings.media_dir)
    db.add(
        HealthCheck(
            checked_at=hour,
            app_version=settings.version_file.read_text().strip(),
            schema_revision=current_revision(get_engine()),
            database_bytes=db.scalar(text("SELECT pg_database_size(current_database())")) or 0,
            disk_total_bytes=disk.total,
            disk_free_bytes=disk.free,
            kiosks_active=db.scalar(
                select(func.count()).where(KioskDevice.last_seen_at >= now - timedelta(hours=1))
            ) or 0,
        )
    )  # fmt: skip
    db.commit()
    return True


def _run_once() -> None:
    with Session(get_engine()) as db:
        check_now(db)


async def health_loop(interval: timedelta = CHECK_INTERVAL) -> None:
    """Runs for the life of the API, first a minute after start (so short-lived test apps write nothing)."""
    await asyncio.sleep(60)
    while True:
        try:
            await asyncio.to_thread(_run_once)
        except Exception:
            log.exception("health check failed")
        await asyncio.sleep(interval.total_seconds())


def record_error(request_id: str, method: str, path: str, status_code: int, error: BaseException | None) -> None:
    """Stores one server error on its own connection (the request's session may be broken). Never raises: a
    database that is down shows up as missing health checks instead."""
    message = str(error).strip().splitlines()[0][:300] if error and str(error).strip() else None
    try:
        with Session(get_engine()) as db:
            db.add(
                ServerError(
                    occurred_at=clock.now(),
                    request_id=request_id,
                    method=method[:10],
                    path=path[:300],
                    status_code=status_code,
                    error_type=type(error).__name__ if error else f"HTTP {status_code}",
                    message=message,
                )
            )
            db.commit()
    except Exception:
        log.exception("could not store server error %s", request_id)
