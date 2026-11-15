"""10 invented visitors with a visit waiting for approval today, for hand testing on the dev database.

Every row is marked: names start with "TEST", company "PT Uji Coba", NIK 317599xxxxxx99nn.
  cd backend && uv run python ../scripts/test_visitors.py add      # adds them (refuses if they already exist)
  cd backend && uv run python ../scripts/test_visitors.py remove   # deletes them, their visits and check-ins
Audit-log entries about them stay: the log is never edited.
"""

import sys
from datetime import timedelta

from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.masters.models import Floor, VisitPurpose
from app.visitors.models import Company, Visitor, VisitorDocument, id_type_id
from app.visitors.router import resolve_company
from app.visits.models import Attendance, VisitDevice, VisitRequest
from app.visits.service import new_ticket

COMPANY = "PT Uji Coba"
PEOPLE = [
    ("TEST Budi Santoso", "0101900"),
    ("TEST Siti Aminah", "4202910"),
    ("TEST Ahmad Fauzi", "0303920"),
    ("TEST Rina Wulandari", "4404930"),
    ("TEST Dedi Kurniawan", "0505940"),
    ("TEST Ayu Lestari", "4606950"),
    ("TEST Fajar Nugroho", "0707960"),
    ("TEST Putri Maharani", "4808970"),
    ("TEST Hadi Prasetyo", "0909980"),
    ("TEST Lina Marlina", "5010990"),
]
DETAILS = "Data uji coba, boleh disetujui atau ditolak."


def nik(birth: str, n: int) -> str:
    return f"317599{birth[:6]}99{n:02d}"  # 16 digits; "99" region and serial mark it as test data


def add(db: Session) -> None:
    niks = [nik(b, i) for i, (_, b) in enumerate(PEOPLE, 1)]
    if db.scalar(select(Visitor.id).where(Visitor.id_number.in_(niks))):
        sys.exit("test visitors already exist; run `remove` first")
    purposes = db.scalars(select(VisitPurpose).filter_by(active=True).order_by(VisitPurpose.id)).all()
    floors = db.scalars(select(Floor).filter_by(active=True).order_by(Floor.id)).all()
    if not purposes or not floors:
        sys.exit("no active visit purpose or floor in Master Data")
    company = resolve_company(db, COMPANY)
    now, today = clock.now(), clock.today()
    for i, ((name, _), id_number) in enumerate(zip(PEOPLE, niks, strict=True)):
        person = Visitor(
            id_type_id=id_type_id(db, "KTP"),
            id_number=id_number,
            name=name,
            phone=f"0812000000{i:02d}",
            email=f"test{i + 1}@ujicoba.test",
            company_id=company.id,
        )
        db.add(person)
        db.flush()
        at = now - timedelta(minutes=5 * (len(PEOPLE) - i))  # spread out, oldest first in the queue
        visit = VisitRequest(
            ticket_code=new_ticket(db),
            visitor_id=person.id,
            company_id=company.id,
            purpose_id=purposes[i % len(purposes)].id,
            floor_id=floors[i % len(floors)].id,
            start_date=today,
            end_date=today,
            details=DETAILS,
            status="PENDING",
            entry_mode="MANUAL",
            created_at=at,
            updated_at=at,
        )
        db.add(visit)
        db.flush()
        print(f"{visit.ticket_code}  {name}")


def remove(db: Session) -> None:
    people = db.scalars(select(Visitor.id).where(Visitor.name.like("TEST %"), Visitor.id_number.like("317599%"))).all()
    visits = db.scalars(select(VisitRequest.id).where(VisitRequest.visitor_id.in_(people))).all()
    for model, col in ((Attendance, Attendance.visit_request_id), (VisitDevice, VisitDevice.visit_request_id)):
        db.execute(delete(model).where(col.in_(visits)))
    db.execute(delete(VisitorDocument).where(VisitorDocument.visitor_id.in_(people)))
    db.execute(delete(VisitRequest).where(VisitRequest.id.in_(visits)))
    db.execute(delete(Visitor).where(Visitor.id.in_(people)))
    db.execute(delete(Company).where(Company.name == COMPANY))  # only test rows ever use this company
    print(f"removed {len(people)} test visitors and {len(visits)} visits")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd not in ("add", "remove"):
        sys.exit(__doc__)
    with Session(create_engine(get_settings().database_url)) as db:
        add(db) if cmd == "add" else remove(db)
        db.commit()
