import io
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from openpyxl import Workbook
from openpyxl.cell import Cell, WriteOnlyCell
from openpyxl.styles import Font
from pydantic import BaseModel, Field
from sqlalchemy import Select, Text, cast, func, or_, select
from sqlalchemy.orm import Session

from app.audit.describe import activity_label, describe
from app.audit.models import AuditEvent
from app.audit.service import record
from app.auth.deps import Staff
from app.core import clock
from app.core.clock import start_of_day
from app.core.db import get_db
from app.core.paging import Page, Paging, paging
from app.rbac.deps import require
from app.rbac.models import Role
from app.reports.router import DATETIME, EXPORT_LIMIT, LEFT, _cell, _local
from app.users.models import AppUser
from app.visitors.models import Visitor
from app.visits.models import VisitRequest

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditOut(BaseModel):
    id: int
    at: datetime = Field(validation_alias="occurred_at")  # the API keeps the short name
    actor_name: str
    action: str
    entity_type: str
    entity_id: int | None
    detail: dict[str, Any] | None
    description: str | None
    entity_name: str | None = None  # who or what the row is about, for a readable log
    summary: str = ""  # the plain sentence the page and the export show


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


def _query(from_: date | None, to: date | None, q: str | None, action: str | None) -> Select[AuditEvent]:
    stmt = select(AuditEvent)
    if from_:
        stmt = stmt.where(AuditEvent.occurred_at >= start_of_day(from_))
    if to:
        stmt = stmt.where(AuditEvent.occurred_at < start_of_day(to + timedelta(days=1)))
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if q:
        # The page shows sentences built from these parts: search the visitor or user named in the row and the
        # detail (ticket code, badge number, username) too, not only the stored columns.
        like = f"%{q}%"
        visitor_ids = select(Visitor.id).where(Visitor.name.ilike(like))
        stmt = stmt.where(
            or_(
                AuditEvent.actor_name.ilike(like),
                AuditEvent.description.ilike(like),
                AuditEvent.entity_type.ilike(like),
                cast(AuditEvent.detail, Text).ilike(like),
                (AuditEvent.entity_type == "visitor") & AuditEvent.entity_id.in_(visitor_ids),
                (AuditEvent.entity_type == "visit_request")
                & AuditEvent.entity_id.in_(select(VisitRequest.id).where(VisitRequest.visitor_id.in_(visitor_ids))),
                (AuditEvent.entity_type == "user")
                & AuditEvent.entity_id.in_(select(AppUser.id).where(AppUser.name.ilike(like))),
            )
        )
    return stmt.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())


def with_summaries(db: Session, rows: list[AuditEvent]) -> list[AuditOut]:
    names = _names(db, rows)
    items = []
    for r in rows:
        name = names.get((r.entity_type, r.entity_id)) if r.entity_id is not None else None
        text = describe(r.action, r.entity_type, r.entity_id, name, r.detail, r.description)
        items.append(
            AuditOut.model_validate(r, from_attributes=True).model_copy(update={"entity_name": name, "summary": text})
        )
    return items


@router.get("", dependencies=[Depends(require("audit.view"))])
def list_audit(
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    q: str | None = None,
    action: str | None = None,
    page: Paging = Depends(paging),
    db: Session = Depends(get_db),
) -> Page[AuditOut]:
    stmt = _query(from_, to, q, action)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = list(db.scalars(stmt.limit(page.limit).offset(page.offset)))
    return Page(items=with_summaries(db, rows), total=total)


@router.get("/export.xlsx")
def export_audit(
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    q: str | None = None,
    action: str | None = None,
    staff: Staff = Depends(require("audit.view", "report.export")),
    db: Session = Depends(get_db),
) -> Response:
    rows = list(db.scalars(_query(from_, to, q, action).limit(EXPORT_LIMIT)))
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Log Aktivitas")
    ws.freeze_panes = "A2"
    for col, width in zip("ABCDE", (20, 26, 30, 90, 16), strict=True):
        ws.column_dimensions[col].width = width

    def cell(value: object, fmt: str | None = None, bold: bool = False) -> Cell:
        c = WriteOnlyCell(ws, _cell(value))  # pyright: ignore[reportArgumentType]  # values are str/datetime/None
        c.alignment = LEFT
        if fmt:
            c.number_format = fmt
        if bold:
            c.font = Font(bold=True)
        return c

    ws.append([cell(h, bold=True) for h in ("Waktu", "Pengguna", "Aktivitas", "Keterangan", "IP")])
    for r, i in zip(rows, with_summaries(db, rows), strict=True):
        ws.append(
            [cell(_local(r.occurred_at), DATETIME), cell(r.actor_name), cell(activity_label(r.action)), cell(i.summary),
             cell(r.ip)]
        )  # fmt: skip
    record(
        db,
        action="EXPORT",
        entity_type="audit",
        entity_id=None,
        staff=staff,
        detail={
            "from": str(from_) if from_ else None,
            "to": str(to) if to else None,
            "action": action,
            "q": q,
            "rows": len(rows),
        },
    )
    db.commit()
    out = io.BytesIO()
    wb.save(out)
    name = f"log-aktivitas-{from_ or 'awal'}-{to or clock.today()}.xlsx"
    return Response(
        out.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
