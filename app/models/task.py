import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enum import TaskPriority, TaskStatus

if TYPE_CHECKING:
    from app.models.team import Team
    from app.models.user import User


class Task(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["team_id", "tenant_id"],
            ["teams.id", "teams.tenant_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["assigned_to_user_id", "team_id", "tenant_id"],
            [
                "team_memberships.user_id",
                "team_memberships.team_id",
                "team_memberships.tenant_id",
            ],
            ondelete="RESTRICT",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), index=True, nullable=False
    )

    team_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), index=True, nullable=False
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[TaskStatus] = mapped_column(
        SAEnum(
            TaskStatus,
            name="status",
            create_constraint=True,
            native_enum=False,
            values_callable=lambda obj: [e.value for e in obj],
            validate_strings=True,
        ),
        default=TaskStatus.TODO,
        server_default=text(f"'{TaskStatus.TODO.value}'"),
        nullable=False,
    )

    priority: Mapped[TaskPriority] = mapped_column(
        SAEnum(
            TaskPriority,
            name="priority",
            create_constraint=True,
            native_enum=False,
            values_callable=lambda obj: [e.value for e in obj],
            validate_strings=True,
        ),
        default=TaskPriority.MEDIUM,
        server_default=text(f"'{TaskPriority.MEDIUM.value}'"),
        nullable=False,
    )

    assigned_to_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=True,
    )

    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )

    due_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ============ relationships =========================

    team: Mapped["Team"] = relationship(back_populates="tasks", foreign_keys=[team_id])

    assignee: Mapped[Optional["User"]] = relationship(
        back_populates="assigned_tasks", foreign_keys=[assigned_to_user_id]
    )

    creator: Mapped["User"] = relationship(
        back_populates="created_tasks", foreign_keys=[created_by_user_id]
    )
