from collections.abc import Callable

from fastapi import Depends, HTTPException

from app.auth.deps import Staff, current_staff


def require(*perms: str) -> Callable[..., Staff]:
    """Dependency: the signed-in staff member, who must hold every listed permission."""

    def dep(staff: Staff = Depends(current_staff)) -> Staff:
        if not set(perms) <= staff.permissions:
            raise HTTPException(403, "forbidden")
        return staff

    return dep
