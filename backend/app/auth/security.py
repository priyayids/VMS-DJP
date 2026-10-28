from datetime import timedelta

import bcrypt
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core import clock
from app.core.config import get_settings

_hasher = PasswordHasher()
# Verified when the username is unknown, so both failure paths take the same time.
DUMMY_HASH = _hasher.hash("timing-equaliser")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


_BCRYPT = ("$2a$", "$2b$", "$2y$")  # hashes imported from the legacy system


def verify_password(password_hash: str, password: str) -> bool:
    if password_hash.startswith(_BCRYPT):
        try:
            return bcrypt.checkpw(password.encode(), password_hash.replace("$2y$", "$2b$", 1).encode())
        except ValueError:
            return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return password_hash.startswith(_BCRYPT) or _hasher.check_needs_rehash(password_hash)


def issue_token(user_id: int, remember: bool = False) -> str:
    s = get_settings()
    now = clock.now()
    ttl = timedelta(days=s.jwt_remember_days) if remember else timedelta(minutes=s.jwt_ttl_minutes)
    payload = {"sub": str(user_id), "iat": now.timestamp(), "exp": now + ttl}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> tuple[int, float]:
    """Returns (user id, issued-at seconds); raises jwt.PyJWTError for any invalid or expired token."""
    # Times are checked against app.core.clock (not PyJWT's wall clock) so the whole app shares one notion of now.
    payload = jwt.decode(
        token,
        get_settings().jwt_secret,
        algorithms=["HS256"],
        options={"require": ["exp", "iat", "sub"], "verify_exp": False, "verify_iat": False},
    )
    if payload["exp"] <= clock.now().timestamp():
        raise jwt.ExpiredSignatureError("token expired")
    return int(payload["sub"]), float(payload["iat"])
