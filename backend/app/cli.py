"""vms-admin: seed default roles, create users and kiosk devices."""

import argparse
import getpass
import os
import secrets
import sys

from sqlalchemy.orm import Session

from app.auth.deps import hash_kiosk_token
from app.auth.security import hash_password
from app.kiosk.models import KioskDevice
from app.rbac.models import Role, RolePermission
from app.rbac.permissions import DEFAULT_ROLES, SYSTEM_ROLE
from app.users.models import AppUser


def seed_defaults(db: Session) -> None:
    for code, (name, perms) in DEFAULT_ROLES.items():
        role = db.query(Role).filter_by(code=code).one_or_none()
        if role is None:
            role = Role(code=code, name=name, is_system=code == SYSTEM_ROLE)
            db.add(role)
            db.flush()
            # Grants are seeded only when the role is created, so later admin edits are never overwritten.
            db.add_all(RolePermission(role_id=role.id, permission_code=p) for p in sorted(perms))
    if super_admin := db.query(Role).filter_by(code=SYSTEM_ROLE).one_or_none():
        have = {p for (p,) in db.query(RolePermission.permission_code).filter_by(role_id=super_admin.id)}
        db.add_all(
            RolePermission(role_id=super_admin.id, permission_code=p) for p in DEFAULT_ROLES[SYSTEM_ROLE][1] - have
        )
    db.flush()


def create_user(db: Session, username: str, name: str, role_code: str, password: str) -> AppUser:
    role = db.query(Role).filter_by(code=role_code).one()
    user = AppUser(username=username, name=name, role_id=role.id, password_hash=hash_password(password))
    db.add(user)
    db.flush()
    return user


def create_kiosk(db: Session, name: str) -> str:
    """Creates a kiosk device and returns its token. Only the hash is stored, so the token is shown once."""
    token = "kiosk_" + secrets.token_urlsafe(32)
    db.add(KioskDevice(name=name, token_hash=hash_kiosk_token(token)))
    db.flush()
    return token


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vms-admin")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed", help="create default roles and permissions")
    u = sub.add_parser("create-user")
    u.add_argument("--username", required=True)
    u.add_argument("--name", required=True)
    u.add_argument("--role", required=True, choices=sorted(DEFAULT_ROLES))
    k = sub.add_parser("create-kiosk")
    k.add_argument("--name", required=True)
    args = parser.parse_args(argv)

    from app.core.db import get_engine

    with Session(get_engine()) as db:
        if args.cmd == "seed":
            seed_defaults(db)
            print("seeded roles:", ", ".join(DEFAULT_ROLES))
        elif args.cmd == "create-user":
            password = os.environ.get("VMS_NEW_PASSWORD") or getpass.getpass("Password: ")
            if len(password) < 10:
                print("password must be at least 10 characters", file=sys.stderr)
                return 1
            create_user(db, args.username, args.name, args.role, password)
            print(f"created user {args.username}")
        else:
            print("kiosk token (shown once, store it in the kiosk config):", create_kiosk(db, args.name))
        db.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
