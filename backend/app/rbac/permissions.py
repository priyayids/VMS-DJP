PERMISSIONS: tuple[str, ...] = (
    "visit.approve",
    "visit.checkin",
    "visit.checkout",
    "visit.invite",  # register a guest from the admin (employee registration)
    "visitor.edit",
    "visitor.view_id",
    "master.manage",
    "user.manage",
    "role.manage",
    "report.export",
    "audit.view",
)

# code -> (name, default grants). Seeding only adds what is missing; it never revokes an admin's change.
DEFAULT_ROLES: dict[str, tuple[str, set[str]]] = {
    "SUPER_ADMIN": ("Super Administrator", set(PERMISSIONS)),
    "SEKSI_PKL": (
        "Seksi PERKASA",
        {"visit.approve", "visit.checkin", "visit.checkout", "visitor.edit", "report.export"},
    ),
    "SECURITY": ("Security", {"visit.checkin", "visit.checkout"}),
}

SYSTEM_ROLE = "SUPER_ADMIN"
LOCKED_PERMISSIONS = frozenset({"user.manage", "role.manage"})
