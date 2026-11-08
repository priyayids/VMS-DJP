"""Notify listeners (the admin live stream) when visits or attendance change

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-28 14:30:00
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TABLES = ("visit_request", "attendance")


def upgrade() -> None:
    # Statement-level: one notification per write, whoever writes (kiosk, desk, legacy import). Delivered on commit.
    op.execute(
        """
        CREATE FUNCTION notify_vms_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_notify('vms_changes', TG_TABLE_NAME);
            RETURN NULL;
        END $$
        """
    )
    for t in TABLES:
        op.execute(
            f"CREATE TRIGGER {t}_notify AFTER INSERT OR UPDATE OR DELETE ON {t} "
            "FOR EACH STATEMENT EXECUTE FUNCTION notify_vms_change()"
        )


def downgrade() -> None:
    for t in TABLES:
        op.execute(f"DROP TRIGGER {t}_notify ON {t}")
    op.execute("DROP FUNCTION notify_vms_change()")
