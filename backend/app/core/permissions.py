"""
Role-Based Access Control (RBAC) Matrix (Phase C2).
"""
from enum import StrEnum
from fastapi import HTTPException, status


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


class Permission(StrEnum):
    ORG_MANAGE = "org:manage"
    MEMBERS_MANAGE = "members:manage"
    BILLING_MANAGE = "billing:manage"
    FINANCE_READ = "finance:read"
    FINANCE_WRITE = "finance:write"
    FINANCE_DELETE = "finance:delete"
    IMPORT_RUN = "import:run"
    COPILOT_USE = "copilot:use"
    AUDIT_READ = "audit:read"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.OWNER: frozenset(Permission),
    Role.ADMIN: frozenset(
        {
            Permission.MEMBERS_MANAGE,
            Permission.FINANCE_READ,
            Permission.FINANCE_WRITE,
            Permission.FINANCE_DELETE,
            Permission.IMPORT_RUN,
            Permission.COPILOT_USE,
            Permission.AUDIT_READ,
        }
    ),
    Role.MEMBER: frozenset(
        {
            Permission.FINANCE_READ,
            Permission.FINANCE_WRITE,
            Permission.IMPORT_RUN,
            Permission.COPILOT_USE,
        }
    ),
    Role.VIEWER: frozenset(
        {
            Permission.FINANCE_READ,
        }
    ),
}


def has_permission(role: str | Role, permission: Permission) -> bool:
    try:
        role_enum = Role(str(role).lower())
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS[role_enum]


def assert_permission(role: str | Role, permission: Permission) -> None:
    if not has_permission(role, permission):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{role}' lacks required permission '{permission.value}'.",
        )
