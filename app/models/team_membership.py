import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, ForeignKeyConstraint, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enum import TeamRole

if TYPE_CHECKING:
    from app.models.team import Team
    from app.models.user import User


class TeamMembership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "team_memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "team_id", name="uq_team_user_membership"),
        UniqueConstraint(
            "user_id", "team_id", "tenant_id", name="uq_user_team_tenant_id"
        ),
        ForeignKeyConstraint(
            ["user_id", "tenant_id"],
            ["tenant_memberships.user_id", "tenant_memberships.tenant_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["team_id", "tenant_id"],
            ["teams.id", "teams.tenant_id"],
            ondelete="RESTRICT",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), index=True, nullable=False
    )

    team_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), index=True, nullable=False
    )

    role: Mapped[TeamRole] = mapped_column(
        SAEnum(
            TeamRole,
            name="role",
            create_constraint=True,
            native_enum=False,
            values_callable=lambda obj: [e.value for e in obj],
            validate_strings=True,
        ),
        default=TeamRole.TEAM_MEMBER,
        server_default=text(f"'{TeamRole.TEAM_MEMBER.value}'"),
        nullable=False,
    )

    # ================relationships=======================

    team: Mapped["Team"] = relationship(
        back_populates="memberships", foreign_keys=[team_id]
    )

    user: Mapped["User"] = relationship(back_populates="team_memberships")
