"""Archive for legacy entry rows that cannot be linked to a visit

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-28 04:06:59.438487
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "legacy_attendance_archive",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("legacy_id", sa.BigInteger(), nullable=False),
        sa.Column("visitor_id", sa.BigInteger(), nullable=True),
        sa.Column("visitor_ref", sa.String(length=255), nullable=True),
        sa.Column("ticket", sa.String(length=50), nullable=True),
        sa.Column("company", sa.String(length=255), nullable=True),
        sa.Column("purpose", sa.String(length=255), nullable=True),
        sa.Column("escort", sa.String(length=255), nullable=True),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_out_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["visitor_id"],
            ["visitor.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("legacy_id"),
    )
    op.create_index(
        op.f("ix_legacy_attendance_archive_visitor_id"), "legacy_attendance_archive", ["visitor_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_legacy_attendance_archive_visitor_id"), table_name="legacy_attendance_archive")
    op.drop_table("legacy_attendance_archive")
