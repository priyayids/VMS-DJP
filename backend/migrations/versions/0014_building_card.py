"""Kartu Visitor: entry mode and image source BUILDING (data read from the building-floor VMS)

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-28 18:00:00
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

_CHECKS = (  # (constraint, table, column, values before this revision)
    ("ck_visit_request_entry_mode", "visit_request", "entry_mode", "'SCAN', 'CAMERA', 'MANUAL', 'STAFF', 'API'"),
    ("ck_visitor_document_source", "visitor_document", "source", "'SCANNER', 'CAMERA', 'LEGACY', 'MANUAL', 'UPLOAD'"),
    ("ck_pending_document_source", "pending_document", "source", "'SCANNER', 'CAMERA'"),
)


def _set(values_extra: str) -> None:
    for name, table, column, values in _CHECKS:
        op.drop_constraint(name, table, type_="check")
        cond = f"{column} IN ({values}{values_extra})"
        op.create_check_constraint(name, table, f"{column} IS NULL OR {cond}" if column == "entry_mode" else cond)


def upgrade() -> None:
    _set(", 'BUILDING'")


def downgrade() -> None:
    op.execute("DELETE FROM pending_document WHERE source = 'BUILDING'")
    op.execute("UPDATE visitor_document SET source = 'MANUAL' WHERE source = 'BUILDING'")
    op.execute("UPDATE visit_request SET entry_mode = 'MANUAL' WHERE entry_mode = 'BUILDING'")
    _set("")
