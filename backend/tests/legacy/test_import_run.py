import struct
import zlib

import pytest

from app.audit.models import AuditEvent
from app.legacy import importer
from app.legacy.cli import run_import
from app.visitors.models import Visitor, VisitorDocument
from app.visits.models import Attendance, VisitRequest


def png(w: int, h: int) -> bytes:
    """A valid, tiny synthetic PNG (no real image data)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\x00" + b"\x00\x00\x00" * w for _ in range(h))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@pytest.fixture
def media(tmp_path):
    src = tmp_path / "legacy-images"
    (src / "vu-1" / "picture").mkdir(parents=True)
    (src / "vu-1" / "ktp").mkdir(parents=True)
    (src / "vu-1" / "picture" / "face1.png").write_bytes(png(4, 3))
    (src / "vu-1" / "ktp" / "card1.png").write_bytes(png(8, 5))
    return src, tmp_path / "media"


def counts(db):
    return {m.__name__: db.query(m).count() for m in (Visitor, VisitRequest, Attendance, VisitorDocument, AuditEvent)}


def test_documents_copied_and_named(legacy_engine, db, media):
    src, dst = media
    report = run_import(legacy_engine, db, src, dst)
    survivor = db.query(Visitor).filter_by(id_number="3174012345670001").one()
    docs = {d.document_type: d for d in db.query(VisitorDocument).filter_by(visitor_id=survivor.id)}
    assert set(docs) == {"FACE_PHOTO", "ID_CARD"}
    card = docs["ID_CARD"]
    assert card.storage_key == f"visitors/{survivor.id}/id_card/{card.id}.png"
    assert (card.source, card.mime, card.width, card.height) == ("LEGACY", "image/png", 8, 5)
    assert (dst / card.storage_key).read_bytes() == (src / "vu-1" / "ktp" / "card1.png").read_bytes()
    c = report.counts["images"]
    assert (c["in"], c["imported"], c["rejected"]) == (5, 2, 3)
    assert ("images", 2, "rejected", "missing_file") in report.rows
    assert ("images", 4, "rejected", "unavailable_legacy_path") in report.rows


def test_rerun_is_idempotent(legacy_engine, db, media):
    src, dst = media
    run_import(legacy_engine, db, src, dst)
    first, files = counts(db), sorted(p.relative_to(dst) for p in dst.rglob("*") if p.is_file())
    run_import(legacy_engine, db, src, dst)
    assert counts(db) == first
    assert sorted(p.relative_to(dst) for p in dst.rglob("*") if p.is_file()) == files


def test_failure_rolls_back_everything(legacy_engine, db, media, monkeypatch):
    before = counts(db)

    def boom(ctx):
        raise RuntimeError("halfway")

    monkeypatch.setattr(importer, "STEPS", [*importer.STEPS[:3], boom, *importer.STEPS[4:]])
    with pytest.raises(RuntimeError):
        run_import(legacy_engine, db, *media)
    assert counts(db) == before
    assert not media[1].exists()


def test_dry_run_writes_nothing(legacy_engine, db, media):
    before = counts(db)
    report = run_import(legacy_engine, db, *media, dry_run=True)
    assert counts(db) == before and not media[1].exists()
    assert report.counts["tbl_visit_request"]["imported"] == 5


def test_reconciliation_holds(legacy_engine, db, media):
    report = run_import(legacy_engine, db, *media)
    assert report.check() is None
    for table, c in report.counts.items():
        assert c["in"] == c["imported"] + c["merged"] + c["archived"] + c["rejected"], table


def test_stale_media_file_with_other_content_is_replaced(legacy_engine, db, media):
    """A rehearsal DB reset reuses ids: an old file at the same key must never stay attached to the new row."""
    src, dst = media
    run_import(legacy_engine, db, src, dst)
    card = db.query(VisitorDocument).filter_by(document_type="ID_CARD").one()
    (dst / card.storage_key).write_bytes(b"someone else's image")
    run_import(legacy_engine, db, src, dst)
    assert (dst / card.storage_key).read_bytes() == (src / "vu-1" / "ktp" / "card1.png").read_bytes()


def test_target_engine_hides_sql_parameters():
    from app.legacy.cli import target_engine

    assert target_engine("postgresql+psycopg://x:y@127.0.0.1:1/z").hide_parameters is True
