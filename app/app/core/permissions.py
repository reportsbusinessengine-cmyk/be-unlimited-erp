"""
RBAC — Role-Based Access Control Engine
========================================
Every API endpoint is protected by:
  1. Valid JWT token        → who are you?
  2. Tenant isolation       → which company?
  3. Role + Permission      → what can you do?

Permission format:  "module:action"
Example:            "sales:create", "hr:read", "accounts:delete"
"""

from enum import Enum
from typing import Set, List, Optional
from fastapi import Depends, HTTPException, status

from app.core.security import get_current_user_payload


# ── Roles ──────────────────────────────────────────────────
class Role(str, Enum):
    SUPER_ADMIN   = "super_admin"    # BE Unlimited team — full system access
    ADMIN         = "admin"          # Company admin — full company access
    MANAGER       = "manager"        # Module manager
    ACCOUNTANT    = "accountant"     # Finance only
    SALES_REP     = "sales_rep"      # Sales + CRM
    WAREHOUSE_MGR = "warehouse_mgr"  # Inventory
    HR_OFFICER    = "hr_officer"     # HR + Payroll
    FLEET_DRIVER  = "fleet_driver"   # Fleet only (read)
    VIEWER        = "viewer"         # Read-only across modules


# ── Permission Sets per Role ───────────────────────────────
ROLE_PERMISSIONS: dict[Role, Set[str]] = {

    Role.SUPER_ADMIN: {"*"},   # wildcard — everything

    Role.ADMIN: {
        "dashboard:read",
        "sales:*", "purchases:*", "warehouse:*",
        "accounts:*", "hr:*", "payroll:*", "fleet:*",
        "marketing:*", "production:*", "crm:*",
        "einvoice:*", "reports:*", "settings:*", "users:*",
        "branches:*", "budget:*",
    },

    Role.MANAGER: {
        "dashboard:read", "reports:read",
        "sales:read", "sales:create", "sales:update",
        "purchases:read", "purchases:create",
        "warehouse:read", "warehouse:update",
        "hr:read", "fleet:read", "fleet:update",
        "crm:*",
    },

    Role.ACCOUNTANT: {
        "dashboard:read",
        "accounts:*", "einvoice:*", "budget:read",
        "sales:read", "purchases:read",
        "reports:read", "payroll:read",
    },

    Role.SALES_REP: {
        "dashboard:read",
        "sales:read", "sales:create", "sales:update",
        "crm:read", "crm:create", "crm:update",
        "einvoice:create", "warehouse:read",
    },

    Role.WAREHOUSE_MGR: {
        "dashboard:read",
        "warehouse:*", "purchases:read",
        "reports:read",
    },

    Role.HR_OFFICER: {
        "dashboard:read",
        "hr:*", "payroll:*", "attendance:*",
        "reports:read",
    },

    Role.FLEET_DRIVER: {
        "fleet:read", "fleet:update",   # update = mark delivery done
    },

    Role.VIEWER: {
        "dashboard:read", "reports:read",
        "sales:read", "purchases:read", "warehouse:read",
        "hr:read", "accounts:read",
    },
}


def check_permission(role: str, required: str) -> bool:
    """
    Check if a role has a required permission.
    Supports wildcard '*' at role level and module level.
    E.g. role has "sales:*" → satisfies "sales:create"
    """
    perms = ROLE_PERMISSIONS.get(Role(role), set())
    if "*" in perms:
        return True                          # super_admin
    if required in perms:
        return True                          # exact match
    module = required.split(":")[0]
    if f"{module}:*" in perms:
        return True                          # module wildcard
    return False


# ── FastAPI Dependency Factory ─────────────────────────────
def require_permission(permission: str):
    """
    Usage in endpoint:
        @router.get("/invoices")
        async def list_invoices(user=Depends(require_permission("sales:read"))):
            ...
    """
    async def _check(payload: dict = Depends(get_current_user_payload)):
        role = payload.get("role", "viewer")
        tenant = payload.get("tenant")
        user_id = payload.get("sub")

        if not check_permission(role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"ليس لديك صلاحية: {permission}",
            )

        # Return enriched user context
        return {
            "user_id": user_id,
            "tenant_id": tenant,
            "role": role,
            "permission": permission,
        }
    return _check


def require_super_admin(payload: dict = Depends(get_current_user_payload)):
    """Only BE Unlimited super admins (for admin panel)."""
    if payload.get("role") != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="هذه المنطقة لمديري النظام فقط")
    return payload
