from app.core.constants import PERMISSIONS


def has_permission(role: str, permission: str) -> bool:
    return permission in PERMISSIONS.get(role, frozenset())


def permissions_for(role: str) -> list[str]:
    return sorted(PERMISSIONS.get(role, frozenset()))
