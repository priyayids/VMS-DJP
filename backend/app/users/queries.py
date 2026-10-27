from sqlalchemy.orm import Session

from app.rbac.models import Role, RolePermission
from app.users.models import AppUser


def seksi_pkl_options(db: Session) -> list[AppUser]:
    """Active users who can approve visits, excluding the system admin role (admins are not desk approvers)."""
    return (
        db.query(AppUser)
        .join(Role, Role.id == AppUser.role_id)
        .join(RolePermission, RolePermission.role_id == Role.id)
        .filter(RolePermission.permission_code == "visit.approve", AppUser.active, ~Role.is_system)
        .order_by(AppUser.name)
        .all()
    )
