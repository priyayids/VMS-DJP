"""Drop the admin page's Kartu Visitor settings: they live only in .env now (vms.ps1 building-setup)

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-31 11:00:00
"""

import sqlalchemy as sa
from alembic import op

from app.core.config import get_settings

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A connection saved only on the admin page would silently switch Kartu Visitor off: stop instead.
    host = op.get_bind().execute(sa.text("SELECT db_host FROM building_setting WHERE db_host <> ''")).scalar()
    if host and not get_settings().building_db_url:
        raise RuntimeError(
            "Kartu Visitor is set on the admin page, not in .env. Run '.\\vms.ps1 building-setup' with the same "
            "values first, then update again."
        )
    op.drop_table("building_setting")


def downgrade() -> None:
    # the empty table, as 0017 made it
    op.create_table(
        "building_setting",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("db_host", sa.String(255)),
        sa.Column("db_port", sa.BigInteger()),
        sa.Column("db_name", sa.String(64)),
        sa.Column("db_user", sa.String(64)),
        sa.Column("db_password", sa.Text()),
        sa.Column("area_code", sa.String(32)),
        sa.Column("instansi_code", sa.String(32)),
        sa.Column("badge_prefix", sa.String(10)),
        sa.Column("media_mode", sa.String(10)),
        sa.Column("media_url", sa.String(255)),
        sa.Column("media_dir", sa.String(255)),
        sa.Column("sftp_host", sa.String(255)),
        sa.Column("sftp_port", sa.BigInteger()),
        sa.Column("sftp_user", sa.String(64)),
        sa.Column("sftp_password", sa.Text()),
        sa.Column("sftp_key", sa.Text()),
        sa.Column("sftp_dir", sa.String(255)),
        sa.Column("sftp_host_key", sa.String(100)),
        sa.Column("updated_by_id", sa.BigInteger(), sa.ForeignKey("app_user.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_building_setting_single_row"),
    )
