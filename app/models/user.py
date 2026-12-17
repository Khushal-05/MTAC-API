from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.task import Task
    from app.models.team import Team
    from app.models.team_membership import TeamMembership
    from app.models.tenant import Tenant
    from app.models.tenant_membership import TenantMembership


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)

    full_name: Mapped[str] = mapped_column(String(150), nullable=False)

    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )

    # ==============RELATIONSHIPS=======================
    tenant_memberships: Mapped[list["TenantMembership"]] = relationship(
        back_populates="user", passive_deletes="all"
    )

    team_memberships: Mapped[list["TeamMembership"]] = relationship(
        back_populates="user", passive_deletes="all"
    )

    assigned_tasks: Mapped[list["Task"]] = relationship(
        back_populates="assignee",
        foreign_keys="Task.assigned_to_user_id",
        passive_deletes="all",
    )

    created_tasks: Mapped[list["Task"]] = relationship(
        back_populates="creator",
        foreign_keys="Task.created_by_user_id",
        passive_deletes="all",
    )

    created_tenants: Mapped[list["Tenant"]] = relationship(
        back_populates="creator",
        foreign_keys="Tenant.created_by_user_id",
        passive_deletes="all",
    )

    created_teams: Mapped[list["Team"]] = relationship(
        back_populates="creator",
        foreign_keys="Team.created_by_user_id",
        passive_deletes="all",
    )
