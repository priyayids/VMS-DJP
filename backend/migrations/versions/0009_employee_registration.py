"""Employee guest registration: who registered a visit, entry mode STAFF, uploaded ID documents, visit.invite

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-15 15:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("visit_request", sa.Column("registered_by", sa.BigInteger, sa.ForeignKey("app_user.id")))
    op.drop_constraint("ck_visit_request_entry_mode", "visit_request", type_="check")
    op.create_check_constraint(
        "ck_visit_request_entry_mode",
        "visit_request",
        "entry_mode IS NULL OR entry_mode IN ('SCAN', 'CAMERA', 'MANUAL', 'STAFF')",
    )
    op.drop_constraint("ck_visitor_document_source", "visitor_document", type_="check")
    op.create_check_constraint(
        "ck_visitor_document_source",
        "visitor_document",
        "source IN ('SCANNER', 'CAMERA', 'LEGACY', 'MANUAL', 'UPLOAD')",
    )
    # The system role has every permission; other roles get this one in Pengguna & Role when wanted.
    op.execute(
        "INSERT INTO role_permission (role_id, permission_code) SELECT id, 'visit.invite' FROM role "
        "WHERE code = 'SUPER_ADMIN' ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.execute("DELETE FROM role_permission WHERE permission_code = 'visit.invite'")
    op.drop_constraint("ck_visitor_document_source", "visitor_document", type_="check")
    op.create_check_constraint(
        "ck_visitor_document_source", "visitor_document", "source IN ('SCANNER', 'CAMERA', 'LEGACY', 'MANUAL')"
    )
    op.drop_constraint("ck_visit_request_entry_mode", "visit_request", type_="check")
    op.create_check_constraint(
        "ck_visit_request_entry_mode",
        "visit_request",
        "entry_mode IS NULL OR entry_mode IN ('SCAN', 'CAMERA', 'MANUAL')",
    )
    op.drop_column("visit_request", "registered_by")
