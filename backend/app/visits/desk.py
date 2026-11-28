"""Desk workflow state changes. Each one locks the visit row, so two desk PCs can't race each other."""

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff
from app.core import clock
from app.masters.models import SeksiStaff
from app.visits.models import Attendance, VisitRequest


def lock_visit(db: Session, visit_id: int) -> VisitRequest:
    visit = db.query(VisitRequest).filter_by(id=visit_id).with_for_update().one_or_none()
    if visit is None:
        raise HTTPException(404, "not_found")
    return visit


def open_attendance(db: Session, visit_id: int) -> Attendance | None:
    return db.query(Attendance).filter_by(visit_request_id=visit_id, checked_out_at=None).one_or_none()


def _decide(db: Session, staff: Staff, visit: VisitRequest, status: str, reason: str | None = None) -> None:
    if visit.status != "PENDING":
        raise HTTPException(409, "invalid_status")
    visit.status, visit.decided_by_user_id, visit.decided_at, visit.reject_reason = (
        status,
        staff.id,
        clock.now(),
        reason,
    )
    action = "APPROVE" if status == "APPROVED" else "REJECT"
    record(
        db,
        action=action,
        entity_type="visit_request",
        entity_id=visit.id,
        staff=staff,
        detail={"ticket_code": visit.ticket_code, **({"reason": reason} if reason else {})},
    )


def _assert_can_check_in(db: Session, visit: VisitRequest, seksi_staff_id: int) -> None:
    if not (visit.start_date <= clock.today() <= visit.end_date):
        raise HTTPException(409, "outside_dates")
    if open_attendance(db, visit.id):
        raise HTTPException(409, "already_inside")
    escort = db.get(SeksiStaff, seksi_staff_id)
    if escort is None or not escort.active:
        raise HTTPException(422, "invalid_reference")


def _check_in(db: Session, staff: Staff, visit: VisitRequest, seksi_staff_id: int) -> None:
    db.add(
        Attendance(
            visit_request_id=visit.id,
            checked_in_at=clock.now(),
            checked_in_by_user_id=staff.id,
            seksi_staff_id=seksi_staff_id,
        )
    )
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:  # the partial unique index caught a concurrent check-in
        raise HTTPException(409, "already_inside") from None
    record(
        db,
        action="CHECK-IN",
        entity_type="visit_request",
        entity_id=visit.id,
        staff=staff,
        detail={"ticket_code": visit.ticket_code},
    )


def approve(db: Session, staff: Staff, visit_id: int) -> VisitRequest:
    visit = lock_visit(db, visit_id)
    _decide(db, staff, visit, "APPROVED")
    return visit


def reject(db: Session, staff: Staff, visit_id: int, reason: str) -> VisitRequest:
    visit = lock_visit(db, visit_id)
    _decide(db, staff, visit, "REJECTED", reason)
    return visit


def check_in(db: Session, staff: Staff, visit_id: int, seksi_staff_id: int) -> VisitRequest:
    visit = lock_visit(db, visit_id)
    if visit.status != "APPROVED":
        raise HTTPException(409, "not_approved")
    _assert_can_check_in(db, visit, seksi_staff_id)
    _check_in(db, staff, visit, seksi_staff_id)
    return visit


def approve_and_check_in(db: Session, staff: Staff, visit_id: int, seksi_staff_id: int) -> VisitRequest:
    visit = lock_visit(db, visit_id)
    if visit.status != "PENDING":
        raise HTTPException(409, "invalid_status")
    _assert_can_check_in(db, visit, seksi_staff_id)  # before approving, so a failed check-in changes nothing
    _decide(db, staff, visit, "APPROVED")
    _check_in(db, staff, visit, seksi_staff_id)
    return visit


def check_out(db: Session, staff: Staff, attendance_id: int) -> VisitRequest:
    attendance = db.query(Attendance).filter_by(id=attendance_id).with_for_update().one_or_none()
    if attendance is None:
        raise HTTPException(404, "not_found")
    if attendance.checked_out_at is not None:
        raise HTTPException(409, "already_checked_out")
    # Allowed even when the visit's dates have passed: overnight data-center work is normal.
    attendance.checked_out_at, attendance.checked_out_by_user_id = clock.now(), staff.id
    visit = db.get_one(VisitRequest, attendance.visit_request_id)
    record(
        db,
        action="CHECK-OUT",
        entity_type="visit_request",
        entity_id=visit.id,
        staff=staff,
        detail={"ticket_code": visit.ticket_code},
    )
    return visit
