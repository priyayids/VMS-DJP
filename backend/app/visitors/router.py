from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.auth.deps import kiosk_or_staff
from app.core.db import get_db
from app.visitors.models import Company

companies_router = APIRouter(prefix="/companies", tags=["visitors"])


class CompanyOut(BaseModel):
    id: int
    name: str


@companies_router.get("", dependencies=[Depends(kiosk_or_staff)])
def companies(q: str = Query(min_length=2, max_length=100), db: Session = Depends(get_db)) -> list[CompanyOut]:
    score = func.word_similarity(q, Company.name)
    rows = (
        db.query(Company)
        .filter(or_(Company.name.ilike(f"%{q}%"), score > 0.4))
        .order_by(score.desc(), Company.name)
        .limit(10)
    )
    return [CompanyOut(id=c.id, name=c.name) for c in rows]
