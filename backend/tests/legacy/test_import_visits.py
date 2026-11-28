from datetime import UTC, date, datetime

import pytest

from app.audit.models import AuditEvent
from app.legacy.importer import import_all
from app.legacy.models import LegacyAttendanceArchive
from app.legacy.report import Report
from app.masters.models import SeksiStaff, VisitPurpose
from app.users.models import AppUser
from app.visitors.models import Visitor
from app.visits.models import Attendance, VisitDevice, VisitRequest
from tests.conftest import type_id


@pytest.fixture
def imported(legacy_engine, db):
    report = Report()
    import_all(legacy_engine, db, report)
    return report


def visit(db, legacy_id):
    return db.query(VisitRequest).filter_by(legacy_id=legacy_id).one()


def test_merged_visitor_keeps_visits(db, imported):
    survivor = db.query(Visitor).filter_by(id_type_id=type_id("KTP"), id_number="3174012345670001").one()
    assert visit(db, 1).visitor_id == survivor.id  # r-1 belonged to the merged duplicate
    assert visit(db, 2).visitor_id == survivor.id
    assert visit(db, 1).ticket_code == "ABCD12EF34"


def test_visit_fields_and_devices(db, imported):
    v = visit(db, 1)
    assert (v.status, v.start_date, v.end_date) == ("APPROVED", date(2026, 10, 20), date(2026, 10, 20))
    assert v.legacy_escort_staff_id == db.query(SeksiStaff).filter_by(legacy_id=21).one().id
    assert [
        (d.device_type, d.device_brand, d.purpose) for d in db.query(VisitDevice).filter_by(visit_request_id=v.id)
    ] == [("Laptop", "Dell", "Konfigurasi")]
    assert visit(db, 2).purpose_id == db.query(VisitPurpose).filter_by(legacy_id=22).one().id  # numeric ref "22"
    assert visit(db, 3).status == "PENDING"


def test_visit_dates_repaired(db, imported):
    assert visit(db, 2).end_date == visit(db, 2).start_date  # NULL end
    assert visit(db, 3).end_date == visit(db, 3).start_date  # end before start
    assert imported.counts["tbl_visit_request"]["note:repaired_dates"] == 2
    assert ("tbl_visit_request", 4, "rejected", "missing_visitor") in imported.rows
    assert ("tbl_visit_request", 3, "note", "missing_master") in imported.rows


def test_seksi_name_matched_and_unmatched(db, imported):
    pkl1 = db.query(AppUser).filter_by(username="pkl1").one()
    pkl2 = db.query(AppUser).filter_by(username="pkl2").one()
    assert visit(db, 1).legacy_seksi_user_id == pkl1.id  # "M Yusuf Arief"
    assert visit(db, 3).legacy_seksi_user_id == pkl2.id  # apostrophe vs backtick
    assert visit(db, 2).legacy_seksi_user_id is None
    assert ("tbl_visit_request", 2, "note", "seksi_unmatched") in imported.rows


def test_attendance_wib_and_repairs(db, imported):
    a1 = db.query(Attendance).filter_by(legacy_id=1).one()
    assert a1.checked_in_at == datetime(2026, 10, 20, 17, 30, tzinfo=UTC)
    c8 = db.query(Attendance).filter_by(legacy_id=8).one()
    assert c8.checked_out_at == c8.checked_in_at  # out before in: closed at check-in, never left "inside"
    assert (
        db.query(Attendance).filter_by(legacy_id=2).one().seksi_staff_id
        == db.query(SeksiStaff).filter_by(legacy_id=22).one().id
    )
    c = imported.counts["tbl_visitor_check"]
    assert (c["in"], c["imported"], c["archived"]) == (10, 4, 6)


def test_old_rows_archived_with_reason(db, imported):
    reasons = {a.legacy_id: a.reason for a in db.query(LegacyAttendanceArchive)}
    assert reasons == {
        3: "no_ticket",
        4: "orphan_ticket",
        5: "no_checkin",
        6: "extra_open",
        9: "never_checked_out",
        10: "no_ticket",
    }
    old = db.query(LegacyAttendanceArchive).filter_by(legacy_id=3).one()
    assert old.visitor_id == db.query(Visitor).filter_by(id_number="3174012345670001").one().id  # NIK used as uuid


def test_extra_open_attendance_archived(db, imported):
    open_rows = db.query(Attendance).filter_by(visit_request_id=visit(db, 3).id, checked_out_at=None).all()
    assert [a.legacy_id for a in open_rows] == [7]


def test_audit_inserted_once(legacy_engine, db, imported):
    import_all(legacy_engine, db, Report())
    rows = db.query(AuditEvent).filter(AuditEvent.legacy_id.isnot(None)).all()
    assert len(rows) == 2
    pkl1 = db.query(AppUser).filter_by(username="pkl1").one()
    approve = next(r for r in rows if r.legacy_id == 1)
    assert (approve.action, approve.entity_type, approve.actor_user_id) == ("APPROVE", "legacy:Visitor", pkl1.id)
    assert imported.check() is None


def test_visitor_uuid_matches_like_mysql(db, imported):
    """MySQL compared uuids case- and trailing-space-insensitively; 5 real visits depend on that."""
    survivor = db.query(Visitor).filter_by(id_number="3174012345670001").one()
    assert visit(db, 5).visitor_id == survivor.id


def test_no_stale_legacy_visitor_shows_as_inside(db, imported):
    """At cutover only entries of visits still valid may be open; the desk's 'inside' list is used in emergencies."""
    open_visits = {a.visit_request_id for a in db.query(Attendance).filter_by(checked_out_at=None)}
    assert open_visits == {visit(db, 3).id}


def test_archive_fallback_only_for_numeric_refs(db, imported):
    row = db.query(LegacyAttendanceArchive).filter_by(legacy_id=10).one()
    assert row.visitor_id is None  # a non-numeric ref must not be stripped to digits and land on a real NIK


def test_rerun_keeps_checkout_done_in_new_system(legacy_engine, db, imported):
    from app.core import clock

    a = db.query(Attendance).filter_by(legacy_id=7).one()
    a.checked_out_at = clock.now()
    db.flush()
    import_all(legacy_engine, db, Report())
    db.refresh(a)
    assert a.checked_out_at is not None
