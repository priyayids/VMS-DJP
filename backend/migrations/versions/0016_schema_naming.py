"""Schema naming review (docs/schema-naming.md): renames only, no data changes

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-28 21:00:00
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

TABLES = [("escort_staff", "seksi_staff")]  # Master Data "Seksi PERKASA"
SEQUENCES = [("escort_staff_id_seq", "seksi_staff_id_seq")]
COLUMNS = [  # (table after the table renames, old, new)
    ("visit_request", "decided_by", "decided_by_user_id"),
    ("visit_request", "registered_by", "registered_by_user_id"),
    ("visit_request", "seksi_pkl_user_id", "legacy_seksi_user_id"),
    ("visit_request", "escort_staff_id", "legacy_escort_staff_id"),
    ("attendance", "checked_in_by", "checked_in_by_user_id"),
    ("attendance", "checked_out_by", "checked_out_by_user_id"),
    ("attendance", "escort_staff_id", "seksi_staff_id"),
    ("audit_event", "at", "occurred_at"),
    ("visit_device", "type", "device_type"),
    ("visit_device", "brand", "device_brand"),
    ("visitor_document", "kind", "document_type"),
]
CONSTRAINTS = [  # names PostgreSQL generated from the old column names, renamed to match the new ones
    ("seksi_staff", "escort_staff_pkey", "seksi_staff_pkey"),
    ("seksi_staff", "escort_staff_legacy_id_key", "seksi_staff_legacy_id_key"),
    ("visit_request", "visit_request_decided_by_fkey", "visit_request_decided_by_user_id_fkey"),
    ("visit_request", "visit_request_registered_by_fkey", "visit_request_registered_by_user_id_fkey"),
    ("visit_request", "visit_request_seksi_pkl_user_id_fkey", "visit_request_legacy_seksi_user_id_fkey"),
    ("visit_request", "visit_request_escort_staff_id_fkey", "visit_request_legacy_escort_staff_id_fkey"),
    ("attendance", "attendance_checked_in_by_fkey", "attendance_checked_in_by_user_id_fkey"),
    ("attendance", "attendance_checked_out_by_fkey", "attendance_checked_out_by_user_id_fkey"),
    ("attendance", "attendance_escort_staff_id_fkey", "attendance_seksi_staff_id_fkey"),
    ("visitor_document", "ck_visitor_document_kind", "ck_visitor_document_document_type"),
]
INDEXES = [
    ("ix_audit_event_at", "ix_audit_event_occurred_at"),
    ("ix_visit_request_registered_by", "ix_visit_request_registered_by_user_id"),
]


def _rename(forward: bool) -> None:
    def pairs(items):  # (old, new) on upgrade, (new, old) on downgrade
        return [(*rest, a, b) if forward else (*rest, b, a) for *rest, a, b in items]

    if forward:
        for old, new in TABLES:
            op.rename_table(old, new)
    for old, new in pairs(SEQUENCES):
        op.execute(f"ALTER SEQUENCE {old} RENAME TO {new}")
    for table, old, new in pairs(COLUMNS):
        op.alter_column(table, old, new_column_name=new)
    for table, old, new in pairs(CONSTRAINTS):  # tables carry their new names here in both directions
        op.execute(f"ALTER TABLE {table} RENAME CONSTRAINT {old} TO {new}")
    for old, new in pairs(INDEXES):
        op.execute(f"ALTER INDEX {old} RENAME TO {new}")
    if not forward:
        for old, new in TABLES:
            op.rename_table(new, old)


def upgrade() -> None:
    _rename(True)


def downgrade() -> None:
    _rename(False)
