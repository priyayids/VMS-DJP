import pytest

from app.core import clock
from app.demo import seed_demo
from app.visitors.models import Visitor
from app.visits.models import Attendance, VisitRequest


def test_seed_demo_fills_an_empty_database_and_refuses_a_second_time(db):
    token = seed_demo(db, "demo-password-1", days=30)
    assert token.startswith("kiosk_")
    assert db.query(Visitor).count() == 90
    assert db.query(VisitRequest).filter(VisitRequest.start_date < clock.today()).count() > 100  # history to report on
    today = db.query(VisitRequest).filter_by(start_date=clock.today())
    assert today.filter_by(status="PENDING").count() > 0  # the approvals page has work to show
    assert db.query(Attendance).filter(Attendance.checked_out_at.is_(None)).count() > 0  # someone is inside
    assert db.query(Attendance).filter(Attendance.checked_out_at < Attendance.checked_in_at).count() == 0
    with pytest.raises(SystemExit):
        seed_demo(db, "demo-password-1", days=30)
