"""Seksi PKL is now called Seksi PERKASA (display name only; the role code SEKSI_PKL stays)

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-15 03:00:00
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # only the default name: a name an admin chose is kept
    op.execute("UPDATE role SET name = 'Seksi PERKASA' WHERE code = 'SEKSI_PKL' AND name = 'Seksi PKL'")


def downgrade() -> None:
    op.execute("UPDATE role SET name = 'Seksi PKL' WHERE code = 'SEKSI_PKL' AND name = 'Seksi PERKASA'")
