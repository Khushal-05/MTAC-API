from collections.abc import AsyncGenerator
from app.db.session import AsyncSessionFactory
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends
from typing import Annotated

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionFactory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise

DbSession = Annotated[AsyncSession, Depends(get_db)]