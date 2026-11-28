from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VMS_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://vms_app:vms_app@127.0.0.1:55432/vms"
    migration_database_url: str = "postgresql+psycopg://vms:vms@127.0.0.1:55432/vms"
    jwt_secret: str = Field(min_length=32)
    jwt_ttl_minutes: int = 240  # 4-hour staff session (no "Ingat saya")
    jwt_remember_days: int = 30  # "Ingat saya" on the admin login
    timezone: str = "Asia/Jakarta"
    version_file: Path = REPO_ROOT / "VERSION"
    skip_schema_guard: bool = False
    max_body_bytes: int = 8 * 1024 * 1024  # two ID images as base64 plus a face photo fit well below this
    integration_docs: bool = True  # /api/integration/docs for the vendor's developers; false hides it in production
    media_dir: Path = REPO_ROOT / "media"  # ID cards and photos; a Docker volume in production
    # Building-floor VMS (read only). No URL: the kiosk hides "Kartu Visitor". See docs/building-db.md.
    # mysql+pymysql://<select-only user>:<password>@<host>:3306/vms_kpdjpnew?charset=latin1
    building_db_url: str | None = None
    building_area_id: str | None = None  # sets_transvisitor.visitor_areaID of the DJP section; unset: not filtered
    building_instansi_id: str | None = None  # visitor_instancID of DJP; unset: not filtered
    building_badge_prefix: str = "T-"  # the visitor types only the number; mock value until the real one is known
    building_media_url: str | None = None  # base URL their image paths are served under, e.g. http://<host>
    # Maintenance reports (docs/operations.md): health checks and server errors are kept this long.
    ops_retention_days: int = 365
    backup_dir: Path | None = None  # the backup folder mounted read only, listed in the maintenance report


@lru_cache
def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]  # jwt_secret comes from the environment
