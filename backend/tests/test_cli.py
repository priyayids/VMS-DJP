from app.cli import create_kiosk, seed_defaults
from app.kiosk.models import KioskDevice
from app.rbac.models import Role, RolePermission


def test_cli_seed_idempotent(db):
    seed_defaults(db)
    seed_defaults(db)
    assert {r.code for r in db.query(Role)} == {"SUPER_ADMIN", "SEKSI_PKL", "SECURITY"}
    pkl = db.query(Role).filter_by(code="SEKSI_PKL").one()
    grants = {p.permission_code for p in db.query(RolePermission).filter_by(role_id=pkl.id)}
    assert grants == {"visit.approve", "visit.checkin", "visit.checkout", "visitor.edit", "report.export"}


def test_cli_seed_keeps_grants_an_admin_added(db):
    seed_defaults(db)
    sec = db.query(Role).filter_by(code="SECURITY").one()
    db.add(RolePermission(role_id=sec.id, permission_code="report.export"))
    db.flush()
    seed_defaults(db)
    assert db.query(RolePermission).filter_by(role_id=sec.id, permission_code="report.export").count() == 1


def test_cli_create_kiosk_stores_hash_only(db):
    token = create_kiosk(db, "Kiosk Lobi")
    assert token.startswith("kiosk_") and len(token) > 40
    device = db.query(KioskDevice).filter_by(name="Kiosk Lobi").one()
    assert token not in device.token_hash


def test_cli_migrate_works_outside_backend(monkeypatch, tmp_path):
    from sqlalchemy import create_engine, text

    from app.cli import main
    from app.core.config import get_settings
    from tests.conftest import recreate_database

    url = recreate_database("vms_cli_migrate")
    monkeypatch.setattr(get_settings(), "migration_database_url", url)
    monkeypatch.chdir(tmp_path)  # the Windows service runs in deploy\server-windows, where .env is
    assert main(["migrate"]) == 0
    engine = create_engine(url)
    with engine.connect() as c:
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar()
    engine.dispose()
