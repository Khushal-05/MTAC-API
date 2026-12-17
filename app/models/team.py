import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.task import Task
    from app.models.team_membership import TeamMembership
    from app.models.tenant import Tenant
    from app.models.user import User


class Team(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "teams"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_tenant_team_name"),
        UniqueConstraint("id", "tenant_id", name="uq_tenant_team_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(String(150), nullable=False)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationship

    tenant: Mapped["Tenant"] = relationship(back_populates="teams")

    memberships: Mapped[list["TeamMembership"]] = relationship(
        back_populates="team",
        foreign_keys="TeamMembership.team_id",
        passive_deletes="all",
    )

    tasks: Mapped[list["Task"]] = relationship(
        back_populates="team", foreign_keys="Task.team_id", passive_deletes="all"
    )

    creator: Mapped["User"] = relationship(
        back_populates="created_teams", foreign_keys=[created_by_user_id]
    )
