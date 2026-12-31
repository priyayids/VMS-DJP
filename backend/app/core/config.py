from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VMS_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://vms_app:vms_app@127.0.0.1:55432/vms"
    migration_database_url: str = "postgresql+psycopg://vms:vms@127.0.0.1:55432/vms"
    jwt_secret: str = Field(min_length=32)
    # Encrypts the passwords saved on the Kartu Visitor admin page (any text, 32+ characters). Losing or changing it
    # only means entering those passwords again.
    settings_key: str = ""  # shorter than 32: no key (compose passes an empty value when it is unset)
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
    building_badge_prefix: str = "VST-"  # shown before the typed digits ("VST-"); display only, not used in the lookup
    # How their stored image values (e.g. dir_uploads/visitor/area_3/webcam/<NAME>-<hex>.png) become files;
    # `vms-admin check-building` tries every mode. http: MEDIA_URL + path. file: MEDIA_DIR + path (a read-only
    # share). inline: the column holds the image itself (base64 or a data: URL). sftp: SFTP_* login, SFTP_DIR on
    # their server + path.
    building_media_mode: Literal["http", "file", "inline", "sftp"] = "http"
    building_media_url: str | None = None  # base URL their image paths are served under, e.g. http://<host>
    building_media_dir: str | None = None  # file: their app folder, the one holding dir_uploads (a read-only share)
    building_sftp_host: str | None = None  # empty: the building database host
    building_sftp_port: int = 22
    building_sftp_user: str | None = None
    building_sftp_password: str = ""  # with a key: the key's passphrase, if it has one
    building_sftp_key_path: str | None = None  # private key file (OpenSSH format); empty: password login
    building_sftp_key: str | None = None  # the key itself, as the admin page stores it; wins over the path
    building_sftp_dir: str = "/"  # their app folder (holding dir_uploads) on their server
    building_sftp_host_key: str | None = None  # SHA256:... fingerprint check-building shows; empty: not pinned
    # Maintenance reports (docs/operations.md): health checks and server errors are kept this long.
    ops_retention_days: int = 365
    backup_dir: Path | None = None  # the backup folder mounted read only, listed in the maintenance report

    # Separate connection fields, an alternative to the URLs above (no URL-encoding of passwords needed).
    # Setting a *_HOST builds that database's URL(s) from these fields, unless the URL setting itself is set.
    db_host: str | None = None
    db_port: int = 5432
    db_name: str = "vms"
    db_user: str | None = None  # runtime user (vms_app)
    db_password: str = ""
    db_migration_user: str | None = None  # schema owner for alembic (vms); unset: keep VMS_MIGRATION_DATABASE_URL
    db_migration_password: str = ""
    building_db_host: str | None = None
    building_db_port: int = 3306
    building_db_name: str = "vms_kpdjpnew"
    building_db_user: str | None = None  # SELECT-only user
    building_db_password: str = ""

    @model_validator(mode="after")
    def _urls_from_fields(self) -> "Settings":
        def url(driver: str, host: str, port: int, name: str, user: str | None, password: str, **query: str) -> str:
            if not user:
                raise ValueError(f"{host}: a user is required when the host is set")
            return URL.create(driver, user, password or None, host, port, name, query).render_as_string(False)

        # A URL set explicitly always wins: tests point VMS_DATABASE_URL at vms_test, and a .env holding
        # these fields must never redirect them to the dev database.
        given = self.model_fields_set
        if self.db_host:
            pg = ("postgresql+psycopg", self.db_host, self.db_port, self.db_name)
            if "database_url" not in given:
                self.database_url = url(*pg, self.db_user, self.db_password)
            if self.db_migration_user and "migration_database_url" not in given:
                self.migration_database_url = url(*pg, self.db_migration_user, self.db_migration_password)
        if self.building_db_host and "building_db_url" not in given:
            self.building_db_url = url(
                "mysql+pymysql",
                self.building_db_host,
                self.building_db_port,
                self.building_db_name,
                self.building_db_user,
                self.building_db_password,
                charset="latin1",
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]  # jwt_secret comes from the environment
