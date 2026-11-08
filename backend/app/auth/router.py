import io
import secrets
from datetime import datetime
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, HTTPException
from PIL import Image, ImageOps
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff, current_staff, load_staff
from app.auth.security import DUMMY_HASH, hash_password, issue_token, needs_rehash, verify_password
from app.core import clock
from app.core.db import get_db
from app.documents import storage
from app.users.models import AppUser

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str
    remember: bool = False


class UserOut(BaseModel):
    id: int
    name: str
    username: str
    role_code: str
    permissions: list[str]
    photo: str | None = None  # API path of the profile photo; the version in it changes with every new photo
    last_login_at: datetime | None = None


class LoginOut(BaseModel):
    access_token: str
    user: UserOut


def photo_path(user_id: int, key: str | None) -> str | None:
    return f"/users/{user_id}/photo?v={PurePosixPath(key).stem}" if key else None


def user_out(s: Staff) -> UserOut:
    return UserOut(
        id=s.id,
        name=s.name,
        username=s.username,
        role_code=s.role_code,
        permissions=sorted(s.permissions),
        photo=photo_path(s.id, s.photo_key),
        last_login_at=s.last_login_at,
    )


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)) -> LoginOut:
    user = db.query(AppUser).filter(func.lower(AppUser.username) == body.username.strip().lower()).one_or_none()
    ok = verify_password(user.password_hash if user else DUMMY_HASH, body.password)
    if not (user and ok and user.active):
        record(
            db,
            action="LOGIN_FAILED",
            entity_type="user",
            entity_id=user.id if user else None,
            detail={"username": body.username.strip()[:100]},
        )
        db.commit()
        raise HTTPException(401, "bad_credentials")
    user.last_login_at = clock.now()
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    staff = load_staff(db, user)
    record(db, action="LOGIN", entity_type="user", entity_id=user.id, staff=staff)
    db.commit()
    return LoginOut(access_token=issue_token(user.id, body.remember), user=user_out(staff))


@router.get("/me")
def me(staff: Staff = Depends(current_staff)) -> UserOut:
    return user_out(staff)


PHOTO_PX = 256
MAX_PHOTO_BYTES = 5 * 1024 * 1024


class PhotoIn(BaseModel):
    image: str = Field(max_length=7_000_000)  # base64, ≈5 MiB


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)  # same rule as accounts made by an administrator
    remember: bool = False  # keep the long "Ingat saya" lifetime for this session's new token


def _set_photo(db: Session, staff: Staff, key: str | None) -> UserOut:
    user = db.get_one(AppUser, staff.id)
    old, user.photo_key = user.photo_key, key
    record(db, action="UPDATE", entity_type="user", entity_id=user.id, staff=staff, detail={"changed": ["photo"]})
    db.commit()
    if old:
        storage.delete(old)  # after the commit: the row never points at a missing file
    return user_out(load_staff(db, user))


@router.put("/me/photo")
def set_my_photo(body: PhotoIn, staff: Staff = Depends(current_staff), db: Session = Depends(get_db)) -> UserOut:
    jpeg, _, _ = storage.decode_jpeg(body.image, MAX_PHOTO_BYTES)  # 422 for anything that is not an image
    square = ImageOps.fit(Image.open(io.BytesIO(jpeg)), (PHOTO_PX, PHOTO_PX))  # centre crop, like the avatar circle
    out = io.BytesIO()
    square.save(out, "JPEG", quality=88)
    key = f"users/{staff.id}/{secrets.token_urlsafe(12)}.jpg"
    storage.write(key, out.getvalue())
    return _set_photo(db, staff, key)


@router.delete("/me/photo")
def remove_my_photo(staff: Staff = Depends(current_staff), db: Session = Depends(get_db)) -> UserOut:
    return _set_photo(db, staff, None)


@router.post("/me/password")
def change_my_password(
    body: PasswordChangeIn, staff: Staff = Depends(current_staff), db: Session = Depends(get_db)
) -> dict[str, str]:
    user = db.get_one(AppUser, staff.id)
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(400, "wrong_password")
    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = clock.now()  # signs out every other session (tokens issued before this)
    record(db, action="UPDATE", entity_type="user", entity_id=user.id, staff=staff, detail={"changed": ["password"]})
    db.commit()
    return {"access_token": issue_token(user.id, body.remember)}  # this session continues
