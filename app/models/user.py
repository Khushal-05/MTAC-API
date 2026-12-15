from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from sqlalchemy import Boolean, String, text
from typing import TYPE_CHECKING, List
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from app.models.task import Task
    from app.models.tenant_membership import TenantMembership
    from app.models.team_membership import TeamMembership
    from app.models.tenant import Tenant
    from app.models.team import Team

class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True,  nullable=False)

    full_name: Mapped[str] = mapped_column(String(150), nullable=False)

    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"), nullable=False)


    # ==============RELATIONSHIPS=======================
    tenant_memberships: Mapped[List["TenantMembership"]] = relationship(
        back_populates="user",
        passive_deletes="all"
    )

    team_memberships: Mapped[List["TeamMembership"]] = relationship(
        back_populates="user",
        passive_deletes="all"
    )

    assigned_tasks: Mapped[List["Task"]] = relationship(
        back_populates="assignee",
        foreign_keys="Task.assigned_to_user_id",
        passive_deletes="all"
    )

    created_tasks: Mapped[List["Task"]] = relationship(
        back_populates="creator",
        foreign_keys="Task.created_by_user_id",
        passive_deletes="all"
    )

    created_tenants: Mapped[List["Tenant"]] = relationship(
        back_populates="creator",
        foreign_keys="Tenant.created_by_user_id",
        passive_deletes="all"
    )

    created_teams: Mapped[List["Team"]] = relationship(
        back_populates="creator",
        foreign_keys="Team.created_by_user_id",
        passive_deletes="all"
    )