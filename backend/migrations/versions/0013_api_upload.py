"""Integration image uploads: POST /uploads returns a short id that POST /visits references

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-15 21:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "api_upload",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("token", sa.String(40), nullable=False, unique=True),
        sa.Column("api_key_id", sa.BigInteger, sa.ForeignKey("api_key.id"), nullable=False),
        sa.Column("storage_key", sa.String(255), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("width", sa.BigInteger, nullable=False),
        sa.Column("height", sa.BigInteger, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_api_upload_api_key_id", "api_upload", ["api_key_id"])
    op.create_index("ix_api_upload_created_at", "api_upload", ["created_at"])


def downgrade() -> None:
    op.drop_table("api_upload")
