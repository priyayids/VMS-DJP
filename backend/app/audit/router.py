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
from app.rbac.models import Role
from app.users.models import AppUser
from app.visitors.models import Visitor
from app.visits.models import VisitRequest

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
    entity_name: str | None = None  # who or what the row is about, for a readable log


def _names(db: Session, events: list[AuditEvent]) -> dict[tuple[str, int], str]:
    """One query per entity type on the page: visitor and user names, role names, the visitor of a visit."""
    ids: dict[str, set[int]] = {}
    for e in events:
        if e.entity_id is not None:
            ids.setdefault(e.entity_type, set()).add(e.entity_id)
    queries = {
        "visitor": lambda i: select(Visitor.id, Visitor.name).where(Visitor.id.in_(i)),
        "user": lambda i: select(AppUser.id, AppUser.name).where(AppUser.id.in_(i)),
        "role": lambda i: select(Role.id, Role.name).where(Role.id.in_(i)),
        "visit_request": lambda i: (
            select(VisitRequest.id, Visitor.name)
            .join(Visitor, Visitor.id == VisitRequest.visitor_id)
            .where(VisitRequest.id.in_(i))
        ),
    }
    return {
        (kind, row_id): name for kind, q in queries.items() if kind in ids for row_id, name in db.execute(q(ids[kind]))
    }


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
    rows = list(
        db.scalars(stmt.order_by(AuditEvent.at.desc(), AuditEvent.id.desc()).limit(page.limit).offset(page.offset))
    )
    names = _names(db, rows)
    items = [
        AuditOut.model_validate(r, from_attributes=True).model_copy(
            update={"entity_name": names.get((r.entity_type, r.entity_id)) if r.entity_id is not None else None}
        )
        for r in rows
    ]
    return Page(items=items, total=total)
