"""Identity types at the API boundary: clients send and receive `id_type_id`; the code stays inside the backend
(and the kiosk's own /kiosk/options, for its texts and scanner choice)."""

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.visitors import validation
from app.visitors.models import IdType, id_type_codes, id_type_id

__all__ = ["IdTypeOut", "KioskIdType", "code_of", "id_type_id", "id_type_name", "id_types"]


class IdTypeOut(BaseModel):
    id: int = Field(description="Send this as id_type_id.")
    name: str
    format: str = Field(description="What the ID number must look like (Indonesian, as shown to visitors).")
    min_length: int
    max_length: int
    charset: str = Field(description="digits, alnum (letters and digits) or alnum_dash (also '-').")


class KioskIdType(IdTypeOut):
    code: str  # the kiosk's own texts and scanner choice are keyed by it


def id_types(db: Session) -> list[IdType]:
    return db.query(IdType).order_by(IdType.sort_order, IdType.id).all()


def id_type_out(t: IdType) -> IdTypeOut:
    return IdTypeOut(
        id=t.id,
        name=t.name,
        format=validation.ID_FORMAT[t.code],
        min_length=validation.ID_MIN_LENGTH[t.code],
        max_length=validation.ID_MAX_LENGTH[t.code],
        charset=validation.ID_CHARSET[t.code],
    )


def kiosk_id_type_out(t: IdType) -> KioskIdType:
    return KioskIdType(**id_type_out(t).model_dump(), code=t.code)


def code_of(db: Session, type_id: int) -> str:
    """The code behind an id sent by a client; 422 for an unknown id."""
    code = id_type_codes(db).get(type_id)
    if code is None:
        raise HTTPException(422, "invalid_id_type")
    return code


def id_type_name(db: Session, type_id: int) -> str:
    if "id_type_names" not in db.info:
        db.info["id_type_names"] = {t.id: t.name for t in id_types(db)}
    return db.info["id_type_names"][type_id]


def clean_number(db: Session, type_id: int, raw: str) -> tuple[str, str]:
    """(code, cleaned number) for a client's id_type_id and ID number; 422 invalid_id_type / invalid_number."""
    code = code_of(db, type_id)
    try:
        return code, validation.clean_id_number(code, raw)
    except ValueError:
        raise HTTPException(422, "invalid_number") from None
