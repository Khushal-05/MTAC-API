import asyncio

from psycopg.errors import UniqueViolation
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models.user import User
from app.schemas.security import Token
from app.schemas.user import UserCreate, UserLogin

_DUMMY_HASH = get_password_hash("dummy-timing-protection-password")

class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def register_user(self, payload: UserCreate) -> User:
        normalized_email = str(payload.email).strip().lower()

        existing_user = await self.session.scalar(
            select(User).where(User.email == normalized_email)
        )

        if existing_user is not None:
            raise ConflictError("A user with this email already exists")

        hashed_password = await asyncio.to_thread(get_password_hash, payload.password)

        user = User(
            email=normalized_email,
            full_name=payload.full_name.strip(),
            hashed_password=hashed_password,
        )

        self.session.add(user)

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            orig = exc.orig
            if(
                isinstance(orig, UniqueViolation)
                and  getattr(orig.diag, "constraint_name", None) == "uq_users_email"
            ):
                raise ConflictError("A user with this email already exists") from exc
            raise

        await self.session.refresh(user)
        return user

    async def authenticate_user(self, payload: UserLogin) -> Token:
        normalized_email = str(payload.email).strip().lower()

        user = await self.session.scalar(
            select(User).where(User.email == normalized_email)
        )

        target_hash = user.hashed_password if user is not None else _DUMMY_HASH
        is_valid = await asyncio.to_thread(
            verify_password, payload.password, target_hash
        )

        if user is None or not is_valid or not user.is_active:
            raise AuthenticationError("Invalid email or password")


        access_token = create_access_token(
            user_id=user.id,
            secret_key=settings.secret_key.get_secret_value(),
        )

        return Token(
            access_token=access_token,
            token_type="bearer",
            expires_in=(settings.access_token_expire_minutes)*60
        )
