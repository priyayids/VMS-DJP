"""Identity types as a table (id_type_id everywhere), integration keys in their own api_key table, foreign-key indexes

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-15 20:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

TYPES = [("KTP", "KTP"), ("SIM", "SIM"), ("NIP", "NIP"), ("PASPOR", "Paspor"), ("LAINNYA", "Lainnya")]
LIVE_ID = "id_number IS NOT NULL AND deleted_at IS NULL"
FK_INDEXES = [
    ("visit_request", "company_id"),
    ("visit_request", "kiosk_id"),
    ("visit_request", "registered_by"),
    ("visit_request", "escort_visitor_id"),
    ("visitor", "company_id"),
    ("visitor_document", "visit_request_id"),
]


def upgrade() -> None:
    # --- identity types: a table referenced by id; the code stays for the program only
    id_type = op.create_table(
        "id_type",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("code", sa.String(10), nullable=False, unique=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("sort_order", sa.BigInteger, nullable=False, server_default="0"),
    )
    op.bulk_insert(id_type, [{"code": c, "name": n, "sort_order": i} for i, (c, n) in enumerate(TYPES)])
    for table in ("visitor", "pending_document"):
        op.add_column(table, sa.Column("id_type_id", sa.BigInteger, sa.ForeignKey("id_type.id")))
        op.execute(f"UPDATE {table} t SET id_type_id = i.id FROM id_type i WHERE i.code = t.id_type")
        op.alter_column(table, "id_type_id", nullable=False)
    op.drop_index("uq_visitor_live_id", "visitor")
    op.drop_constraint("ck_visitor_id_type", "visitor", type_="check")
    op.drop_column("visitor", "id_type")
    op.drop_column("pending_document", "id_type")
    op.create_index(
        "uq_visitor_live_id", "visitor", ["id_type_id", "id_number"], unique=True, postgresql_where=sa.text(LIVE_ID)
    )

    # --- integration keys: their own table, moved out of kiosk_device with the visits and audit rows they made
    op.create_table(
        "api_key",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("allowed_ips", sa.String(500)),
        sa.Column("last_seen_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.add_column("visit_request", sa.Column("api_key_id", sa.BigInteger, sa.ForeignKey("api_key.id")))
    op.add_column("audit_event", sa.Column("api_key_id", sa.BigInteger, sa.ForeignKey("api_key.id")))
    op.execute(
        "INSERT INTO api_key (id, name, token_hash, active, allowed_ips, last_seen_at, created_at, updated_at) "
        "OVERRIDING SYSTEM VALUE "
        "SELECT id, name, token_hash, active, allowed_ips, last_seen_at, created_at, updated_at "
        "FROM kiosk_device WHERE kind = 'API'"
    )
    op.execute(
        "SELECT setval(pg_get_serial_sequence('api_key', 'id'), COALESCE((SELECT max(id) FROM api_key), 0) + 1, false)"
    )
    for table in ("visit_request", "audit_event"):
        op.execute(
            f"UPDATE {table} SET api_key_id = kiosk_id, kiosk_id = NULL WHERE kiosk_id IN (SELECT id FROM api_key)"
        )
    op.execute("DELETE FROM kiosk_device WHERE kind = 'API'")
    op.drop_constraint("ck_kiosk_device_kind", "kiosk_device", type_="check")
    op.drop_column("kiosk_device", "kind")
    op.drop_column("kiosk_device", "allowed_ips")

    # --- indexes on foreign keys used by filters, reports and visitor history (Postgres does not add them itself)
    for table, col in [*FK_INDEXES, ("visit_request", "api_key_id")]:
        op.create_index(f"ix_{table}_{col}", table, [col])


def downgrade() -> None:
    for table, col in [*FK_INDEXES, ("visit_request", "api_key_id")]:
        op.drop_index(f"ix_{table}_{col}", table)

    op.add_column("kiosk_device", sa.Column("allowed_ips", sa.String(500)))
    op.add_column("kiosk_device", sa.Column("kind", sa.String(10), nullable=False, server_default="KIOSK"))
    op.create_check_constraint("ck_kiosk_device_kind", "kiosk_device", "kind IN ('KIOSK', 'API')")
    # kiosk_device ids are not free for the keys' ids any more: give moved keys new ones and repoint their rows
    op.execute("ALTER TABLE api_key ADD COLUMN device_id BIGINT")
    op.execute(
        "WITH moved AS (INSERT INTO kiosk_device "
        "(name, token_hash, active, allowed_ips, last_seen_at, kind, created_at, updated_at) "
        "SELECT name, token_hash, active, allowed_ips, last_seen_at, 'API', created_at, updated_at "
        "FROM api_key RETURNING id, token_hash) UPDATE api_key a SET device_id = m.id FROM moved m "
        "WHERE m.token_hash = a.token_hash"
    )
    for table in ("visit_request", "audit_event"):
        op.execute(f"UPDATE {table} t SET kiosk_id = a.device_id FROM api_key a WHERE t.api_key_id = a.id")
        op.drop_column(table, "api_key_id")
    op.drop_table("api_key")

    op.drop_index("uq_visitor_live_id", "visitor")
    for table in ("visitor", "pending_document"):
        op.add_column(table, sa.Column("id_type", sa.String(10)))
        op.execute(f"UPDATE {table} t SET id_type = i.code FROM id_type i WHERE i.id = t.id_type_id")
        op.alter_column(table, "id_type", nullable=False)
        op.drop_column(table, "id_type_id")
    op.create_check_constraint("ck_visitor_id_type", "visitor", "id_type IN ('KTP', 'SIM', 'NIP', 'PASPOR', 'LAINNYA')")
    op.create_index(
        "uq_visitor_live_id", "visitor", ["id_type", "id_number"], unique=True, postgresql_where=sa.text(LIVE_ID)
    )
    op.drop_table("id_type")
