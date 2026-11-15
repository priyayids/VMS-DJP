"""Integration API: kiosk_device.kind (KIOSK or API key of another system), entry mode API

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-15 16:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("kiosk_device", sa.Column("kind", sa.String(10), nullable=False, server_default="KIOSK"))
    op.create_check_constraint("ck_kiosk_device_kind", "kiosk_device", "kind IN ('KIOSK', 'API')")
    op.drop_constraint("ck_visit_request_entry_mode", "visit_request", type_="check")
    op.create_check_constraint(
        "ck_visit_request_entry_mode",
        "visit_request",
        "entry_mode IS NULL OR entry_mode IN ('SCAN', 'CAMERA', 'MANUAL', 'STAFF', 'API')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_visit_request_entry_mode", "visit_request", type_="check")
    op.create_check_constraint(
        "ck_visit_request_entry_mode",
        "visit_request",
        "entry_mode IS NULL OR entry_mode IN ('SCAN', 'CAMERA', 'MANUAL', 'STAFF')",
    )
    op.drop_constraint("ck_kiosk_device_kind", "kiosk_device", type_="check")
    op.drop_column("kiosk_device", "kind")
