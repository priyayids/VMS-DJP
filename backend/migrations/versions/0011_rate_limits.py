"""Rate limits (counters shared by all API workers) and an IP allowlist per integration key

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-15 18:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rate_limit",
        sa.Column("key", sa.String(200), primary_key=True),
        sa.Column("window_start", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("hits", sa.Integer, nullable=False),
    )
    # comma-separated IPs / CIDR ranges the key may be used from; NULL = any address
    op.add_column("kiosk_device", sa.Column("allowed_ips", sa.String(500)))


def downgrade() -> None:
    op.drop_column("kiosk_device", "allowed_ips")
    op.drop_table("rate_limit")
