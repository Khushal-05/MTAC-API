import logging
from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rate_limiter import (
    LOGIN_RATE_LIMIT_POLICY,
    SlidingWindowRateLimiter,
)
from app.core.security import TokenInvalidationError, decode_access_token
from app.db.session import AsyncSessionFactory
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)

logger = logging.getLogger(__name__)


async def get_db() -> AsyncGenerator[AsyncSession]:
    async with AsyncSessionFactory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: DbSession,
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise credentials_exception

    try:
        payload = decode_access_token(
            token=credentials.credentials,
            secret_key=settings.secret_key.get_secret_value(),
        )
    except TokenInvalidationError as exc:
        raise credentials_exception from exc

    user = await session.scalar(select(User).where(User.id == payload.sub))
    if user is None or not user.is_active:
        raise credentials_exception

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


RedisDep = Annotated[Redis, Depends(get_redis)]


def get_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    return request.app.state.rate_limiter


RateLimiterDep = Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)]


async def enforce_login_rate_limit(request: Request, rate_limiter: RateLimiterDep) -> None:
    if request.client is None or not request.client.host:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to determine client IP address.",
        )

    try:
        result = await rate_limiter.check_and_record(
            scope="login",
            identifier=request.client.host,
            policy=LOGIN_RATE_LIMIT_POLICY,
        )
    except RedisError as exc:
        logger.exception("Rate limiter unavailable due to Redis error")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable. Please try again later.",
        ) from exc

    if not result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please try again later.",
            headers={"Retry-After": str(result.retry_after_seconds)},
        )
