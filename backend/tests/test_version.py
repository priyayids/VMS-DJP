import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_version_reports_file_version(client):
    r = client.get("/api/version")
    assert r.status_code == 200
    assert r.json()["version"] == Settings(jwt_secret="x" * 32).version_file.read_text().strip()


def test_settings_rejects_short_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(jwt_secret="x" * 10)
