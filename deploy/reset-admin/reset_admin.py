"""Reset one active SUPER_ADMIN's username and password on the DJP VMS server.

Run through reset-admin.ps1: it uses the installed Python runtime, cd's to the program folder so .env is read,
and passes the password through VMS_RESET_PASSWORD (never on the command line or in logs). The password is
hashed with the app's hash_password; only app_user is updated, plus an audit_event row.
"""

import argparse
import json
import os
import re
import sys

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.audit.service import record
from app.auth.security import hash_password
from app.core import clock
from app.core.db import get_engine
from app.rbac.models import Role
from app.rbac.permissions import SYSTEM_ROLE
from app.users.models import AppUser

USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,100}$")
PASSWORD_MIN = 10
PASSWORD_MAX = 200


class ResetError(Exception):
    """A problem the operator can fix; printed without a traceback."""


def list_admins(db: Session) -> list[dict[str, object]]:
    rows = db.execute(
        select(AppUser, Role.code)
        .join(Role, AppUser.role_id == Role.id)
        .where(AppUser.active.is_(True), Role.code == SYSTEM_ROLE)
        .order_by(func.lower(AppUser.username))
    ).all()
    return [
        {
            "id": user.id,
            "username": user.username,
            "name": user.name,
            "role": role_code,
            "last_login": user.last_login_at.astimezone().strftime("%Y-%m-%d %H:%M")
            if user.last_login_at
            else "never",
        }
        for user, role_code in rows
    ]


def reset_admin(db: Session, user_id: int, new_username: str, password: str) -> tuple[str, list[str]]:
    if not USERNAME_RE.fullmatch(new_username):
        raise ResetError("username must be 3-100 letters, digits, dot, dash or underscore")
    if not (PASSWORD_MIN <= len(password) <= PASSWORD_MAX):
        raise ResetError(f"password must be {PASSWORD_MIN}-{PASSWORD_MAX} characters")
    user = db.get(AppUser, user_id)
    if user is None or not user.active:
        raise ResetError("account not found or inactive")
    role = db.get(Role, user.role_id)
    if role is None or role.code != SYSTEM_ROLE:
        raise ResetError("account is not an active SUPER_ADMIN")
    taken = db.scalar(
        select(AppUser.id)
        .where(
            func.lower(AppUser.username) == new_username.lower(),
            AppUser.active.is_(True),
            AppUser.id != user.id,
        )
        .limit(1)
    )
    if taken is not None:
        raise ResetError(f"username '{new_username}' is already used by another active account")
    changed = []
    if user.username != new_username:
        user.username = new_username
        changed.append("username")
    user.password_hash = hash_password(password)
    user.password_changed_at = clock.now()  # signs out every session issued before this
    changed.append("password")
    record(db, action="UPDATE", entity_type="user", entity_id=user.id, detail={"changed": changed})
    return user.username, changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reset an active SUPER_ADMIN account in the local VMS database.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list active SUPER_ADMIN accounts as JSON")
    apply_parser = sub.add_parser("apply", help="reset one account's username and password")
    apply_parser.add_argument("--user-id", type=int, required=True)
    apply_parser.add_argument("--username", required=True)
    args = parser.parse_args(argv)

    password = os.environ.get("VMS_RESET_PASSWORD", "") if args.cmd == "apply" else ""
    if args.cmd == "apply" and not password:
        print("ERROR: VMS_RESET_PASSWORD is not set", file=sys.stderr)
        return 1
    try:
        with Session(get_engine()) as db:
            if args.cmd == "list":
                print(json.dumps(list_admins(db)))
                return 0
            try:
                username, changed = reset_admin(db, args.user_id, args.username, password)
                db.commit()
            except IntegrityError:
                db.rollback()
                raise ResetError("username is already used by another active account") from None
            print(f"Reset account id={args.user_id}: username '{username}', changed: {', '.join(changed)}")
            return 0
    except ResetError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    except SQLAlchemyError as e:
        print(f"ERROR: database error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
