from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import DbSession

router = APIRouter()


@router.get("/db-test")
async def test_db(session: DbSession):
    print(f"Session ID: {id(session)} | Engine ID: {id(session.bind)}")
    result = await session.execute(text("SELECT 1"))
    value = result.scalar_one()

    return {
        "database_connection": value,
        "session_id": id(session),
        "engine_id": id(session.bind),
    }


@router.get("/db-test/failure")
async def test_db_failure(session: DbSession):
    await session.execute(text("SELECT 1"))
    raise RuntimeError("Testing session cleanup")
