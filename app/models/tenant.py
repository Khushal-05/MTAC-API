import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import String, ForeignKey, Uuid, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.tenant_membership import TenantMembership
    from app.models.team import Team
    from app.models.user import User

class Tenant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tenants"

    name: Mapped[str] = mapped_column(String(150), nullable=False)

    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)

    created_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)

    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    #==============relationships=========================
    memberships: Mapped[List["TenantMembership"]] = relationship(
        back_populates="tenant",
        passive_deletes="all"
    )

    teams: Mapped[List["Team"]] = relationship(
        back_populates="tenant",
        passive_deletes="all"
    )

    creator: Mapped["User"] = relationship(
        back_populates="created_tenants",
        foreign_keys=[created_by_user_id]
    )
