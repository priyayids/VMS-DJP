"""Operations data for the maintenance reports: hourly health checks and server errors

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-28 20:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "health_check",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("app_version", sa.String(20), nullable=False),
        sa.Column("schema_revision", sa.String(32)),
        sa.Column("database_bytes", sa.BigInteger(), nullable=False),
        sa.Column("disk_total_bytes", sa.BigInteger(), nullable=False),
        sa.Column("disk_free_bytes", sa.BigInteger(), nullable=False),
        sa.Column("kiosks_active", sa.Integer(), nullable=False),
    )
    op.create_index("ix_health_check_checked_at", "health_check", ["checked_at"], unique=True)
    op.create_table(
        "server_error",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("path", sa.String(300), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("error_type", sa.String(100), nullable=False),
        sa.Column("message", sa.Text()),
    )
    op.create_index("ix_server_error_occurred_at", "server_error", ["occurred_at"])


def downgrade() -> None:
    op.drop_table("server_error")
    op.drop_table("health_check")
