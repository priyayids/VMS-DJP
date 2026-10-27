import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_version_reports_file_version(client):
    r = client.get("/api/version")
    assert r.status_code == 200
    assert r.json()["version"] == "0.1.0"


def test_settings_rejects_short_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(jwt_secret="x" * 10)
