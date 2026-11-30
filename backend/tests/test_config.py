import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture(autouse=True)
def no_url_env(monkeypatch):
    """conftest sets these for the suite; here they would count as explicitly set URLs."""
    monkeypatch.delenv("VMS_DATABASE_URL", raising=False)
    monkeypatch.delenv("VMS_MIGRATION_DATABASE_URL", raising=False)


def settings(**kw: object) -> Settings:
    return Settings(_env_file=None, jwt_secret="x" * 32, **kw)  # pyright: ignore[reportCallIssue]


def test_urls_kept_without_host():
    s = settings(database_url="postgresql+psycopg://a:b@h/vms")
    assert s.database_url == "postgresql+psycopg://a:b@h/vms"
    assert s.building_db_url is None


def test_fields_build_urls_and_encode_passwords():
    s = settings(
        db_host="10.0.0.5",
        db_user="vms_app",
        db_password="p@ss:w/rd",
        db_migration_user="vms",
        db_migration_password="o",
        building_db_host="10.0.0.20",
        building_db_user="vms_ro",
        building_db_password="r#1",
    )
    assert s.database_url == "postgresql+psycopg://vms_app:p%40ss%3Aw%2Frd@10.0.0.5:5432/vms"
    assert s.migration_database_url == "postgresql+psycopg://vms:o@10.0.0.5:5432/vms"
    assert s.building_db_url == "mysql+pymysql://vms_ro:r%231@10.0.0.20:3306/vms_kpdjpnew?charset=latin1"


def test_migration_url_default_kept_without_migration_user():
    s = settings(db_host="h", db_user="u")
    assert s.database_url == "postgresql+psycopg://u@h:5432/vms"
    assert s.migration_database_url == "postgresql+psycopg://vms:vms@127.0.0.1:55432/vms"


def test_url_in_environment_beats_fields_in_env_file(tmp_path, monkeypatch):
    # conftest points VMS_DATABASE_URL at vms_test; a developer's .env must not redirect the suite to the dev DB
    env = tmp_path / ".env"
    env.write_text("VMS_DB_HOST=127.0.0.1\nVMS_DB_USER=vms_app\nVMS_DB_MIGRATION_USER=vms\n")
    monkeypatch.setenv("VMS_DATABASE_URL", "postgresql+psycopg://a@h/vms_test")
    monkeypatch.setenv("VMS_MIGRATION_DATABASE_URL", "postgresql+psycopg://o@h/vms_test")
    s = Settings(_env_file=env, jwt_secret="x" * 32)  # pyright: ignore[reportCallIssue]
    assert (s.database_url, s.migration_database_url) == (
        "postgresql+psycopg://a@h/vms_test",
        "postgresql+psycopg://o@h/vms_test",
    )


def test_host_without_user_fails():
    with pytest.raises(ValidationError, match="user is required"):
        settings(building_db_host="10.0.0.20")
