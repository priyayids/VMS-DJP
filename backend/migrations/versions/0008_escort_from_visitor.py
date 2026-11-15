"""Kiosk pendamping from visitor data, Seksi PERKASA from Master Data (escort_staff)

New visits store the pendamping as a visitor (escort_visitor_id) and Seksi PERKASA as a Master Data entry
(seksi_staff_id). Old visits keep escort_staff_id / seksi_pkl_user_id exactly as recorded.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-15 04:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("visit_request", sa.Column("escort_visitor_id", sa.BigInteger, sa.ForeignKey("visitor.id")))
    op.add_column("visit_request", sa.Column("seksi_staff_id", sa.BigInteger, sa.ForeignKey("escort_staff.id")))


def downgrade() -> None:
    op.drop_column("visit_request", "seksi_staff_id")
    op.drop_column("visit_request", "escort_visitor_id")
