"""Imports every model so Base.metadata is complete (Alembic, tests)."""

from app.audit.models import AuditEvent
from app.building.models import BuildingSetting
from app.core.ratelimit import RateLimit
from app.documents.models import PendingDocument
from app.integration.models import ApiKey, ApiUpload
from app.kiosk.models import KioskDevice
from app.legacy.models import LegacyAttendanceArchive
from app.masters.models import DeviceBrand, DeviceType, Floor, SeksiStaff, VisitPurpose
from app.ops.models import HealthCheck, ServerError
from app.rbac.models import Role, RolePermission
from app.users.models import AppUser
from app.visitors.models import Company, IdType, Visitor, VisitorDocument
from app.visits.models import Attendance, VisitDevice, VisitRequest

__all__ = [
    "ApiKey",
    "ApiUpload",
    "BuildingSetting",
    "IdType",
    "PendingDocument",
    "LegacyAttendanceArchive",
    "AuditEvent",
    "KioskDevice",
    "RateLimit",
    "DeviceBrand",
    "DeviceType",
    "SeksiStaff",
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
    "HealthCheck",
    "ServerError",
]
