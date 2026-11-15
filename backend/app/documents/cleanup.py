"""Scheduled removal of temporary images: kiosk card scans never registered, and integration uploads never used.

Both hold personal data and are only meant to live an hour. The API runs this every CLEANUP_INTERVAL; with several
worker processes, a Postgres advisory lock lets only one of them clean per run.
"""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import clock
from app.core.db import get_engine
from app.documents import storage
from app.documents.models import PENDING_TTL, PendingDocument
from app.integration.models import UPLOAD_TTL, ApiUpload

CLEANUP_INTERVAL = timedelta(minutes=15)
_LOCK = 72_410_001  # any constant shared by the workers
log = logging.getLogger("vms.cleanup")


def purge_temporary(db: Session) -> int:
    """Deletes expired temporary images (rows, then files after the commit); returns how many. 0 when another
    worker holds the lock this run."""
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK}):
        return 0
    now = clock.now()
    expired = [
        *db.query(PendingDocument).filter(PendingDocument.created_at < now - PENDING_TTL),
        *db.query(ApiUpload).filter(ApiUpload.created_at < now - UPLOAD_TTL),
    ]
    keys = [row.storage_key for row in expired]
    for row in expired:
        db.delete(row)
    db.commit()  # releases the lock; files go only once their rows are gone, so nothing points at a missing file
    for key in keys:
        storage.delete(key)
    return len(keys)


def _run_once() -> None:
    with Session(get_engine()) as db:
        if n := purge_temporary(db):
            log.info("removed %d expired temporary image(s)", n)


async def cleanup_loop(interval: timedelta = CLEANUP_INTERVAL) -> None:
    """Runs for the life of the API; one failed run is logged and the next one tries again."""
    while True:
        await asyncio.sleep(interval.total_seconds())
        try:
            await asyncio.to_thread(_run_once)
        except Exception:
            log.exception("temporary image cleanup failed")
