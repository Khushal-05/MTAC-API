import enum


class TenantRole(str, enum.Enum):
    TENANT_ADMIN = "tenant_admin"
    TENANT_MEMBER = "tenant_member"


class TeamRole(str, enum.Enum):
    TEAM_ADMIN = "team_admin"
    TEAM_MEMBER = "team_member"


class TaskStatus(str, enum.Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class TaskPriority(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
