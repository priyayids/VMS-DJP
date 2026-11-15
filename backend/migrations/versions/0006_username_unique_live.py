"""Username unique among live accounts only, so a deleted account's username can be reused

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-15 10:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("uq_app_user_username", table_name="app_user")
    op.create_index(
        "uq_app_user_username",
        "app_user",
        [sa.literal_column("lower(username)")],
        unique=True,
        postgresql_where=sa.text("active"),
    )


def downgrade() -> None:
    # fails if a username was reused after a delete; rename one of the pair first
    op.drop_index("uq_app_user_username", table_name="app_user")
    op.create_index("uq_app_user_username", "app_user", [sa.literal_column("lower(username)")], unique=True)
