import uuid
from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import get_db, get_rate_limiter, get_redis
from app.core.config import settings
from app.core.exceptions import AuthenticationError
from app.core.rate_limiter import SlidingWindowRateLimiter
from app.main import app
from app.models.user import User
from app.services.auth import AuthService

_SENTINEL = object()

ClientFactory = Callable[[str], AbstractAsyncContextManager[AsyncClient]]


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession]:
    """isolated transactional session rolled back after each test"""
    engine = create_async_engine(str(settings.database_url))
    async with engine.connect() as conn:
        transaction = await conn.begin()
        session_factory = async_sessionmaker(
            bind=conn,
            class_=AsyncSession,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        async with session_factory() as session:
            yield session
        await transaction.rollback()
    await engine.dispose()


@pytest.fixture
def client_factory(
    db_session: AsyncSession,
    redis_client: Redis,
) -> ClientFactory:
    """Factory yielding an AsyncClient for a specific client IP while safely
    restoring only the dependency overrides managed by this fixture."""

    test_limiter = SlidingWindowRateLimiter(redis_client)

    async def override_get_db() -> AsyncGenerator[AsyncSession]:
        yield db_session

    overrides = {
        get_db: override_get_db,
        get_redis: lambda: redis_client,
        get_rate_limiter: lambda: test_limiter,
    }

    @asynccontextmanager
    async def _create_client(
        client_ip: str = "198.51.100.1",
    ) -> AsyncGenerator[AsyncClient]:
        previous = {dep: app.dependency_overrides.get(dep, _SENTINEL) for dep in overrides}
        app.dependency_overrides.update(overrides)
        try:
            async with AsyncClient(
                transport=ASGITransport(app=app, client=(client_ip, 50000)),
                base_url="http://testserver/api/v1",
            ) as ac:
                yield ac
        finally:
            for dep, prev_value in previous.items():
                if prev_value is _SENTINEL:
                    app.dependency_overrides.pop(dep, None)
                else:
                    app.dependency_overrides[dep] = prev_value

    return _create_client


@pytest.fixture
async def client(client_factory: ClientFactory) -> AsyncGenerator[AsyncClient]:
    """Default HTTPX async client using the shared client_factory."""
    async with client_factory("198.51.100.1") as ac:
        yield ac


@pytest.fixture
def user_payload() -> dict[str, str]:
    unique_id = uuid.uuid4().hex[:8]
    return {
        "email": f"Alice.{unique_id}@example.COM ",
        "full_name": "  Alice Johnson  ",
        "password": "StrongPassword123!",
    }


# =================== Tests =====================


async def test_register_new_user_returns_201(
    client: AsyncClient, user_payload: dict[str, str]
) -> None:
    response = await client.post("/auth/register", json=user_payload)

    assert response.status_code == 201

    data = response.json()

    assert uuid.UUID(data["id"])
    assert data["email"] == user_payload["email"].strip().lower()
    assert data["full_name"] == "Alice Johnson"
    assert data["is_active"] is True
    assert "created_at" in data
    assert "hashed_password" not in data
    assert "password" not in data


async def test_register_duplicate_email_returns_409(
    client: AsyncClient, user_payload: dict[str, str]
) -> None:

    first = await client.post("/auth/register", json=user_payload)
    assert first.status_code == 201

    duplicate_payload = {**user_payload, "email": user_payload["email"].upper()}
    second = await client.post("/auth/register", json=duplicate_payload)

    assert second.status_code == 409
    assert "already exists" in second.json()["detail"].lower()


async def test_login_with_correct_credentials_returns_200(
    client: AsyncClient, user_payload: dict[str, str]
) -> None:
    await client.post("/auth/register", json=user_payload)

    response = await client.post(
        "/auth/login",
        json={
            "email": user_payload["email"],
            "password": user_payload["password"],
        },
    )

    assert response.status_code == 200

    data = response.json()
    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str) and len(data["access_token"]) > 20
    assert data["expires_in"] == settings.access_token_expire_minutes * 60


async def test_login_with_incorrect_password_returns_401(
    client: AsyncClient, user_payload: dict[str, str]
) -> None:
    await client.post("/auth/register", json=user_payload)

    response = await client.post(
        "/auth/login",
        json={
            "email": user_payload["email"],
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


async def test_login_with_nonexistent_email_returns_401(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/auth/login",
        json={
            "email": f"nonexistent.{uuid.uuid4().hex[:8]}@example.com",
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


async def test_login_with_inactive_account_returns_401(
    client: AsyncClient,
    db_session: AsyncSession,
    user_payload: dict[str, str],
) -> None:
    reg = await client.post("/auth/register", json=user_payload)
    user_id = uuid.UUID(reg.json()["id"])

    await db_session.execute(update(User).where(User.id == user_id).values(is_active=False))
    await db_session.commit()

    response = await client.post(
        "/auth/login",
        json={
            "email": user_payload["email"],
            "password": user_payload["password"],
        },
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


async def test_access_me_without_token_returns_401(
    client: AsyncClient,
) -> None:
    response = await client.get("/users/me")

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


async def test_access_me_with_invalid_token_returns_401(
    client: AsyncClient,
) -> None:
    response = await client.get(
        "/users/me",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


async def test_access_me_with_valid_token_returns_200(
    client: AsyncClient, user_payload: dict[str, str]
) -> None:
    await client.post("/auth/register", json=user_payload)
    login = await client.post(
        "/auth/login",
        json={
            "email": user_payload["email"],
            "password": user_payload["password"],
        },
    )

    token = login.json()["access_token"]

    response = await client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == user_payload["email"].strip().lower()
    assert data["full_name"] == "Alice Johnson"
    assert data["is_active"] is True
    assert "hashed_password" not in data


async def test_login_rate_limit_allows_first_five_and_blocks_sixth_with_429(
    client: AsyncClient,
) -> None:
    # user registration
    user_payload = {
        "email": "ratelimit.user@example.com",
        "full_name": "Rate Limit User",
        "password": "StrongPassword123!",
    }
    reg_res = await client.post("/auth/register", json=user_payload)
    assert reg_res.status_code == 201

    # first 5 requests with mix credentials (200) and invalid credentials (401)
    for attempt in range(5):
        password = user_payload["password"] if attempt % 2 == 0 else "WrongPassword333!"
        res = await client.post(
            "/auth/login",
            json={"email": user_payload["email"], "password": password},
        )
        assert res.status_code in (200, 401)
        assert res.status_code != 429

    blocked = await client.post(
        "/auth/login",
        json=user_payload,
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    retry_after = int(blocked.headers["Retry-After"])
    assert 1 <= retry_after <= 60


async def test_login_rate_limit_different_client_ip_has_independent_allowance(
    client_factory: ClientFactory,
) -> None:
    # exhaust all 5 attempts from ip 1
    async with client_factory("203.0.113.10") as client_one:
        for _ in range(5):
            res = await client_one.post(
                "/auth/login",
                json={
                    "email": "nobody@example.com",
                    "password": "Password123!",
                },
            )
            assert res.status_code == 401

        blocked = await client_one.post(
            "/auth/login",
            json={
                "email": "nobody@example.com",
                "password": "Password123!",
            },
        )
        assert blocked.status_code == 429

    # ip 2 still be allowed (returns 401 from auth, not 429)
    async with client_factory("203.0.113.20") as client_two:
        res_ip_two = await client_two.post(
            "/auth/login",
            json={
                "email": "nobody@example.com",
                "password": "Password123!",
            },
        )
        assert res_ip_two.status_code == 401


async def test_rate_limited_request_does_not_execute_authentication(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # spy/mock on the authentication service function called by the login route
    auth_spy = AsyncMock(side_effect=AuthenticationError("Invalid credentials"))
    monkeypatch.setattr(AuthService, "authenticate_user", auth_spy)

    for _ in range(5):
        res = await client.post(
            "/auth/login",
            json={
                "email": "spy@example.com",
                "password": "Password123!",
            },
        )
        assert res.status_code == 401

    assert auth_spy.await_count == 5

    blocked = await client.post(
        "/auth/login",
        json={
            "email": "spy@example.com",
            "password": "Password123!",
        },
    )
    assert blocked.status_code == 429
    assert auth_spy.await_count == 5


async def test_login_fails_closed_with_503_when_redis_is_unavailable(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failing_limiter = AsyncMock(spec=SlidingWindowRateLimiter)
    failing_limiter.check_and_record.side_effect = RedisConnectionError("Redis Connection Refused")

    auth_spy = AsyncMock()
    monkeypatch.setattr(AuthService, "authenticate_user", auth_spy)

    previous = app.dependency_overrides.get(get_rate_limiter, _SENTINEL)
    app.dependency_overrides[get_rate_limiter] = lambda: failing_limiter

    try:
        response = await client.post(
            "/auth/login",
            json={
                "email": "user@example.com",
                "password": "StrongPassword123!",
            },
        )
    finally:
        if previous is _SENTINEL:
            app.dependency_overrides.pop(get_rate_limiter, None)
        else:
            app.dependency_overrides[get_rate_limiter] = previous

    assert response.status_code == 503
    assert "temporarily unavailable" in response.json()["detail"].lower()
    assert auth_spy.await_count == 0
