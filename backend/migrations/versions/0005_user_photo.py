"""Profile photo for staff accounts

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-28 20:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("app_user", sa.Column("photo_key", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("app_user", "photo_key")
