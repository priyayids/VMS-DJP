"""Scheduled cleanup of temporary images: expired kiosk scans and integration uploads go, fresh ones stay."""

import asyncio
from datetime import timedelta

from app.cli import create_kiosk, new_api_key
from app.core import clock
from app.documents import cleanup, storage
from app.documents.models import PendingDocument
from app.integration.models import ApiUpload
from app.kiosk.models import KioskDevice
from tests.conftest import make_pending


def _upload(db, key_id: int, token: str, age: timedelta) -> ApiUpload:
    storage.write(f"pending/{token}.jpg", b"jpeg bytes")
    u = ApiUpload(
        token=token, api_key_id=key_id, storage_key=f"pending/{token}.jpg", sha256="0" * 64, width=1, height=1
    )
    db.add(u)
    db.flush()
    u.created_at = clock.now() - age
    db.flush()
    return u


def test_purge_removes_only_expired_rows_and_files(db):
    create_kiosk(db, "Kiosk Lobby")
    kiosk_id = db.query(KioskDevice.id).scalar()
    old_scan = db.query(PendingDocument).filter_by(token=make_pending(db, kiosk_id, age_minutes=61)).one()
    new_scan = db.query(PendingDocument).filter_by(token=make_pending(db, kiosk_id, age_minutes=5)).one()
    key = new_api_key(db, "VMS Gedung")[0]
    old_up, new_up = (
        _upload(db, key.id, "upl_oldoldold", timedelta(hours=2)),
        _upload(db, key.id, "upl_newnewnew", timedelta(minutes=10)),
    )
    old_files = [old_scan.storage_key, old_up.storage_key]
    assert cleanup.purge_temporary(db) == 2
    assert not any(storage.path_for(k).exists() for k in old_files)  # personal data really gone from disk
    assert storage.path_for(new_scan.storage_key).exists() and storage.path_for(new_up.storage_key).exists()
    assert {p.token for p in db.query(PendingDocument)} == {new_scan.token}
    assert {u.token for u in db.query(ApiUpload)} == {"upl_newnewnew"}
    assert cleanup.purge_temporary(db) == 0  # nothing left to do


def test_loop_runs_on_schedule_and_survives_a_failed_run(monkeypatch):
    calls = []

    def run_once():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database briefly down")  # logged; the next run still happens

    monkeypatch.setattr(cleanup, "_run_once", run_once)

    async def main():
        task = asyncio.create_task(cleanup.cleanup_loop(timedelta(milliseconds=10)))
        await asyncio.sleep(0.1)
        task.cancel()

    asyncio.run(main())
    assert len(calls) >= 2
