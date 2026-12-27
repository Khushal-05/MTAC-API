import uuid
from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import get_db
from app.core.config import settings
from app.main import app
from app.models.user import User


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
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient]:
    """HTTPX async client wired to FastAPI with the transactional test session"""
    async def override_get_db() -> AsyncGenerator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(
        transport = ASGITransport(app=app),
        base_url="http://testserver/api/v1",
    ) as ac:
        yield ac
    app.dependency_overrides.clear()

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

async def test_register_duplicate_email_return_409(
        client: AsyncClient, user_payload: dict[str, str]
) -> None:

    first = await client.post("/auth/register", json=user_payload)
    assert first.status_code == 201

    duplicate_payload = {**user_payload, "email": user_payload["email"].upper()}
    second = await client.post("/auth/register", json=duplicate_payload)

    assert second.status_code == 409
    assert "already exists" in second.json()["detail"].lower()

async def test_login_with_correct_credentials_return_200(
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

async def test_login_with_nonexistential_email_returns_401(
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

    await db_session.execute(
        update(User).where(User.id == user_id).values(is_active=False)
    )
    await db_session.commit()

    response = await client.post(
        "/auth/login",
        json={
            "email": user_payload["email"],
            "password": user_payload["password"],
        }
    )

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"

async def test_access_me_without_token_returns_401(
        client: AsyncClient,
) -> None:
    response = await client.get("/users/me")

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"

async def test_access_me_with_invalid_token_reutrns_401(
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
    login = await  client.post(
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
