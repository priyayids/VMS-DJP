from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.audit.models import AuditEvent
from app.core.clock import start_of_day
from app.core.db import get_db
from app.core.paging import Page, Paging, paging
from app.rbac.deps import require

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditOut(BaseModel):
    id: int
    at: datetime
    actor_name: str
    action: str
    entity_type: str
    entity_id: int | None
    detail: dict[str, Any] | None
    description: str | None


@router.get("", dependencies=[Depends(require("audit.view"))])
def list_audit(
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    q: str | None = None,
    action: str | None = None,
    page: Paging = Depends(paging),
    db: Session = Depends(get_db),
) -> Page[AuditOut]:
    stmt = select(AuditEvent)
    if from_:
        stmt = stmt.where(AuditEvent.at >= start_of_day(from_))
    if to:
        stmt = stmt.where(AuditEvent.at < start_of_day(to + timedelta(days=1)))
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                AuditEvent.actor_name.ilike(like),
                AuditEvent.description.ilike(like),
                AuditEvent.entity_type.ilike(like),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditEvent.at.desc(), AuditEvent.id.desc()).limit(page.limit).offset(page.offset))
    return Page(items=[AuditOut.model_validate(r, from_attributes=True) for r in rows], total=total)
