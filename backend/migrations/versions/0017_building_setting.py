"""Kartu Visitor settings from the admin page (used while .env sets no building database)

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-30 16:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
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


def downgrade() -> None:
    op.drop_table("building_setting")
