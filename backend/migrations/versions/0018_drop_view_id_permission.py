"""Drop the visitor.view_id permission: every staff member sees full ID numbers and ID card images (owner's ruling
2026-12-31); each look is still logged

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-31 10:00:00
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM role_permission WHERE permission_code = 'visitor.view_id'")


def downgrade() -> None:
    op.execute(
        "INSERT INTO role_permission (role_id, permission_code) "
        "SELECT id, 'visitor.view_id' FROM role WHERE code = 'SUPER_ADMIN' ON CONFLICT DO NOTHING"
    )
