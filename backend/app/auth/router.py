import io
import secrets
from datetime import datetime
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, HTTPException, Request
from PIL import Image, ImageOps
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.deps import Staff, current_staff, load_staff
from app.auth.security import DUMMY_HASH, hash_password, issue_token, needs_rehash, verify_password
from app.core import clock, ratelimit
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


LOGIN_WINDOW = 5 * 60
LOGIN_FAILS_PER_USER = 10  # per username + IP: slows password guessing on one account
LOGIN_FAILS_PER_IP = 30  # per IP over all usernames: slows trying one password on many accounts


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)) -> LoginOut:
    name = body.username.strip().lower()
    ip = request.client.host if request.client else "-"  # the real client: uvicorn trusts the proxy's X-Forwarded-For
    user_key, ip_key = f"login:{name[:100]}:{ip}", f"login-ip:{ip}"
    ratelimit.blocked(user_key, LOGIN_FAILS_PER_USER, LOGIN_WINDOW, "too_many_attempts")
    ratelimit.blocked(ip_key, LOGIN_FAILS_PER_IP, LOGIN_WINDOW, "too_many_attempts")
    username = func.lower(AppUser.username) == name
    user = db.query(AppUser).filter(username, AppUser.active).one_or_none()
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
        for key in (user_key, ip_key):  # counted here, refused by blocked() on the next attempt
            ratelimit.add(key, LOGIN_WINDOW)
        raise HTTPException(401, "bad_credentials")
    ratelimit.reset(user_key)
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
