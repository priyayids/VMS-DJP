"""The 2026-12-31 cutover: the import reads a PostgreSQL copy of the legacy tables, clears the new server's
transaction data first, and keeps accounts made on the new server."""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.audit.models import AuditEvent
from app.cli import seed_defaults
from app.legacy.cli import run_import
from app.legacy.to_pg import copy_to_schema
from app.masters.models import Floor
from app.rbac.models import Role
from app.users.models import AppUser
from app.visitors.models import Company, Visitor, VisitorDocument
from app.visits.models import Attendance, VisitRequest
from tests.conftest import OWNER, TEST_DB, make_kiosk
from tests.legacy.test_import_run import media  # noqa: F401  (fixture)

SCHEMA = "legacy_test"


@pytest.fixture
def owner_db():
    """As on the server: the schema owner, who may TRUNCATE the audit log. Rolled back after the test."""
    engine = create_engine(f"{OWNER}/{TEST_DB}")
    conn = engine.connect()
    outer = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    outer.rollback()
    conn.close()
    engine.dispose()


@pytest.fixture(scope="module")
def pg_source(legacy_engine):
    owner = create_engine(f"{OWNER}/{TEST_DB}")
    counts = copy_to_schema(legacy_engine, owner, SCHEMA)
    src = create_engine(f"{OWNER}/{TEST_DB}", connect_args={"options": f"-csearch_path={SCHEMA}"})
    yield src, counts
    src.dispose()
    with owner.begin() as c:
        c.execute(text(f"DROP SCHEMA {SCHEMA} CASCADE"))
    owner.dispose()


def snapshot(db) -> dict[str, list[tuple]]:
    """Each imported table's rows without generated ids, foreign ids and timestamps: what the data says."""
    out = {}
    for model in (Visitor, VisitRequest, Attendance, VisitorDocument, AuditEvent, Company):
        cols = [
            c.name
            for c in model.__table__.columns
            if c.name not in ("id", "created_at", "updated_at", "storage_key")
            and not (c.name.endswith("_id") and c.name != "legacy_id")
        ]
        rows = db.execute(text(f"SELECT {', '.join(cols)} FROM {model.__tablename__}")).all()
        out[model.__tablename__] = sorted((tuple(r) for r in rows), key=repr)
    return out


def test_copy_has_every_legacy_table_and_row(legacy_engine, pg_source):
    _, counts = pg_source
    assert set(counts) == set(inspect(legacy_engine).get_table_names())
    with legacy_engine.connect() as c:
        for table, n in counts.items():
            assert c.execute(text(f"SELECT count(*) FROM `{table}`")).scalar() == n, table


def test_import_from_pg_copy_equals_import_from_mysql(legacy_engine, pg_source, owner_db, media):  # noqa: F811
    src, dst = media
    from_mysql = run_import(legacy_engine, owner_db, src, dst, clear=True)
    mysql_rows = snapshot(owner_db)
    from_pg = run_import(pg_source[0], owner_db, src, dst, clear=True)
    assert {t: dict(c) for t, c in from_pg.counts.items()} == {t: dict(c) for t, c in from_mysql.counts.items()}
    assert sorted(from_pg.rows) == sorted(from_mysql.rows)
    assert snapshot(owner_db) == mysql_rows


def test_clear_removes_test_data_and_keeps_setup(pg_source, owner_db, media):  # noqa: F811
    src, dst = media
    seed_defaults(owner_db)  # roles, as on an installed server
    kiosk, _ = make_kiosk(owner_db)
    staff = AppUser(
        username="petugas.baru", name="Petugas Baru", password_hash="x", role_id=owner_db.query(Role).first().id
    )
    floor = Floor(name="Lantai Uji")
    test_company = Company(name="PT Uji Coba", normalized_name="PT UJI COBA")
    owner_db.add_all([staff, floor, test_company])
    owner_db.flush()
    tester = Visitor(name="Tamu Uji", id_type_id=1, id_number="3174000000000099", company_id=test_company.id)
    owner_db.add(tester)
    owner_db.flush()
    doc = VisitorDocument(
        visitor_id=tester.id,
        document_type="FACE_PHOTO",
        source="CAMERA",
        sha256="0" * 64,
        mime="image/png",
        storage_key=f"visitors/{tester.id}/face_photo/test.png",
    )
    owner_db.add(doc)
    owner_db.add(AuditEvent(actor_name="tester", action="BADGE_LOOKUP", entity_type="building"))
    owner_db.flush()
    photo = dst / doc.storage_key
    photo.parent.mkdir(parents=True)
    photo.write_bytes(b"test photo")
    staff_id, floor_id, kiosk_id = staff.id, floor.id, kiosk.id

    run_import(pg_source[0], owner_db, src, dst, clear=True)

    assert owner_db.query(Visitor).filter_by(id_number="3174000000000099").count() == 0
    assert owner_db.query(Company).filter_by(name="PT Uji Coba").count() == 0
    assert owner_db.query(AuditEvent).filter_by(action="BADGE_LOOKUP").count() == 0
    assert not photo.exists()
    # what stays: accounts, kiosks, master data
    assert owner_db.get(AppUser, staff_id) and owner_db.get(Floor, floor_id)
    assert owner_db.query(type(kiosk)).filter_by(id=kiosk_id).count() == 1
    # and the old data is in
    assert owner_db.query(Visitor).filter(Visitor.legacy_id.isnot(None)).count() > 0


def test_username_on_new_server_wins(pg_source, owner_db, media):  # noqa: F811
    seed_defaults(owner_db)
    pkl = owner_db.query(Role).filter_by(code="SEKSI_PKL").one()
    mine = AppUser(username="PKL1", name="Petugas PKL Baru", password_hash="new-server", role_id=pkl.id)
    owner_db.add(mine)
    owner_db.flush()

    report = run_import(pg_source[0], owner_db, *media, clear=True)

    assert owner_db.query(AppUser).filter(text("lower(username) = 'pkl1'")).all() == [mine]
    assert mine.password_hash == "new-server" and mine.legacy_id is None
    assert ("tbl_user", 2, "merged", "username_on_new_server") in report.rows
    # the old account's work is credited to the new-server account: its audit lines and the visits it handled
    assert owner_db.query(AuditEvent).filter_by(actor_user_id=mine.id).count() > 0
    assert owner_db.query(VisitRequest).filter_by(legacy_seksi_user_id=mine.id).count() > 0


def test_master_named_on_new_server_is_used_not_doubled(pg_source, owner_db, media):  # noqa: F811
    with pg_source[0].connect() as c:
        old_floor, old_id = c.execute(text("SELECT floor, id FROM tbl_master_floor ORDER BY id LIMIT 1")).one()
    mine = Floor(name=f"  {old_floor.upper()} ")
    owner_db.add(mine)
    owner_db.flush()

    report = run_import(pg_source[0], owner_db, *media, clear=True)

    same = [f for f in owner_db.query(Floor) if " ".join(f.name.split()).lower() == " ".join(old_floor.split()).lower()]
    assert same == [mine] and mine.legacy_id is None
    assert ("tbl_master_floor", old_id, "merged", "name_on_new_server") in report.rows
    assert owner_db.query(VisitRequest).filter_by(floor_id=mine.id).count() > 0
