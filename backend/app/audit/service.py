from contextvars import ContextVar
from typing import Any

from sqlalchemy.orm import Session

from app.audit.models import AuditEvent
from app.auth.deps import ApiClient, Kiosk, Staff

# The caller's address, set per request by the middleware in app.main; every audit row records it.
client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)


def record(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: int | None,
    staff: Staff | None = None,
    kiosk: Kiosk | None = None,
    api: ApiClient | None = None,
    detail: dict[str, Any] | None = None,
    ip: str | None = None,
) -> None:
    """Adds an audit row to the caller's transaction, so it commits or rolls back with the change it describes."""
    actor = staff.name if staff else kiosk.name if kiosk else api.name if api else "system"
    db.add(
        AuditEvent(
            actor_user_id=staff.id if staff else None,
            actor_name=actor,
            kiosk_id=kiosk.id if kiosk else None,
            api_key_id=api.id if api else None,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            detail=detail,
            ip=ip or client_ip.get(),
        )
    )
