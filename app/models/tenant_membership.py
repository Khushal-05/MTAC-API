import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enum import TenantRole

if TYPE_CHECKING:
    from app.models.tenant import Tenant
    from app.models.user import User


class TenantMembership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tenant_memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "tenant_id", name="uq_tenant_user_membership"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )

    role: Mapped[TenantRole] = mapped_column(
        SAEnum(
            TenantRole,
            name="role",
            create_constraint=True,
            native_enum=False,
            values_callable=lambda obj: [e.value for e in obj],
            validate_strings=True,
        ),
        default=TenantRole.TENANT_MEMBER,
        server_default=text(f"'{TenantRole.TENANT_MEMBER.value}'"),
        nullable=False,
    )

    # Relationships

    tenant: Mapped["Tenant"] = relationship(back_populates="memberships")

    user: Mapped["User"] = relationship(back_populates="tenant_memberships")
