import pytest

from app.legacy.importer import import_all
from app.legacy.report import Report
from app.masters.models import EscortStaff, Floor, VisitPurpose
from app.rbac.models import Role
from app.users.models import AppUser
from app.visitors.models import Company, Visitor


@pytest.fixture
def imported(legacy_engine, db):
    report = Report()
    import_all(legacy_engine, db, report)
    return report


def test_users_keep_bcrypt_and_role(db, imported):
    u = db.query(AppUser).filter_by(username="pkl1").one()
    assert u.password_hash.startswith("$2a$") and u.legacy_id == 2
    assert db.get(Role, u.role_id).code == "SEKSI_PKL"
    assert imported.counts["tbl_user"]["imported"] == 4


def test_unknown_usergroup_rejected(db, imported):
    assert db.query(AppUser).filter_by(username="tamu1").count() == 0
    assert ("tbl_user", 5, "rejected", "unknown_usergroup") in imported.rows


def test_masters_imported_once(db, imported):
    assert db.query(Floor).filter(Floor.legacy_id.isnot(None)).count() == 2
    assert db.query(VisitPurpose).filter_by(legacy_id=22).one().name == "Lainnya"
    assert db.query(EscortStaff).filter_by(legacy_id=21).one().name == "Staf Satu"


def test_duplicate_visitors_merged_and_counted(db, imported):
    budi = db.query(Visitor).filter_by(id_type="KTP", id_number="3174012345670001").all()
    assert len(budi) == 1 and budi[0].legacy_id == 2 and budi[0].name == "BUDI C"  # newest row survives
    c = imported.counts["tbl_visitor"]
    assert (c["in"], c["imported"], c["merged"], c["note:needs_review_id"]) == (5, 4, 1, 2)
    assert imported.check() is None


def test_null_id_and_bad_format_visitors_flagged(db, imported):
    assert db.query(Visitor).filter_by(legacy_id=3).one().needs_review is True
    nip = db.query(Visitor).filter_by(legacy_id=5).one()
    assert (nip.id_type, nip.id_number, nip.needs_review) == ("NIP", "12345", True)
    passport = db.query(Visitor).filter_by(legacy_id=4).one()
    assert (passport.id_type, passport.id_number, passport.needs_review) == ("PASPOR", "X1234567", False)


def test_company_spellings_merged(db, imported):
    pni = db.query(Company).filter_by(normalized_name="PNI").one()
    assert {v.company_id for v in db.query(Visitor).filter(Visitor.legacy_id.in_([2, 4]))} == {pni.id}
    assert {"PNI", "PT PNI"} <= imported.company_spellings["PNI"]
