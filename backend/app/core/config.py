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
    jwt_ttl_minutes: int = 480
    timezone: str = "Asia/Jakarta"
    version_file: Path = REPO_ROOT / "VERSION"
    skip_schema_guard: bool = False
    media_dir: Path = REPO_ROOT / "media"  # ID cards and photos; a Docker volume in production


@lru_cache
def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]  # jwt_secret comes from the environment
