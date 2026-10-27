from datetime import timedelta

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


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def issue_token(user_id: int) -> str:
    s = get_settings()
    now = clock.now()
    payload = {"sub": str(user_id), "iat": now.timestamp(), "exp": now + timedelta(minutes=s.jwt_ttl_minutes)}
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
