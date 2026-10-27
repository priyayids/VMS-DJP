"""Imports every model so Base.metadata is complete (Alembic, tests)."""

from app.audit.models import AuditEvent
from app.documents.models import PendingDocument
from app.kiosk.models import KioskDevice
from app.legacy.models import LegacyAttendanceArchive
from app.masters.models import DeviceBrand, DeviceType, EscortStaff, Floor, VisitPurpose
from app.rbac.models import Role, RolePermission
from app.users.models import AppUser
from app.visitors.models import Company, Visitor, VisitorDocument
from app.visits.models import Attendance, VisitDevice, VisitRequest

__all__ = [
    "PendingDocument",
    "LegacyAttendanceArchive",
    "AuditEvent",
    "KioskDevice",
    "DeviceBrand",
    "DeviceType",
    "EscortStaff",
    "Floor",
    "VisitPurpose",
    "Role",
    "RolePermission",
    "AppUser",
    "Company",
    "Visitor",
    "VisitorDocument",
    "Attendance",
    "VisitDevice",
    "VisitRequest",
]
