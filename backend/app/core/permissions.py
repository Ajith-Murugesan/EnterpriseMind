from enum import StrEnum


class RoleName(StrEnum):
    ADMIN = "ADMIN"
    MANAGER = "MANAGER"
    EMPLOYEE = "EMPLOYEE"
    SUPPORT_AGENT = "SUPPORT_AGENT"


class PermissionCode(StrEnum):
    DOCUMENT_READ = "document:read"
    DOCUMENT_MANAGE = "document:manage"
    TOOL_EXECUTE = "tool:execute"
    AGENT_EXECUTE = "agent:execute"
    APPROVAL_REVIEW = "approval:review"
    ANALYTICS_READ = "analytics:read"
    ADMIN_MANAGE = "admin:manage"


ROLE_PERMISSIONS: dict[RoleName, set[PermissionCode]] = {
    RoleName.ADMIN: set(PermissionCode),
    RoleName.MANAGER: {
        PermissionCode.DOCUMENT_READ,
        PermissionCode.DOCUMENT_MANAGE,
        PermissionCode.TOOL_EXECUTE,
        PermissionCode.AGENT_EXECUTE,
        PermissionCode.APPROVAL_REVIEW,
        PermissionCode.ANALYTICS_READ,
    },
    RoleName.EMPLOYEE: {
        PermissionCode.DOCUMENT_READ,
        PermissionCode.TOOL_EXECUTE,
        PermissionCode.AGENT_EXECUTE,
    },
    RoleName.SUPPORT_AGENT: {
        PermissionCode.DOCUMENT_READ,
        PermissionCode.TOOL_EXECUTE,
        PermissionCode.AGENT_EXECUTE,
        PermissionCode.APPROVAL_REVIEW,
    },
}
