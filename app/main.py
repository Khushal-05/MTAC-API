from fastapi import FastAPI
from sqlalchemy import text
from app.core.config import settings
from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator
from app.db.session import engine
from app.api.v1.endpoints.health import router as health_router
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    
    try:
        logger.info("Starting up: verifying database connection pool...")
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info("Database Connection verified.")
        yield
    finally:
        logger.info("Shutting Down: disposing database engine...")
        await engine.dispose()
        logger.info("Database engine disposed cleanly.")

app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.include_router(health_router, prefix="/api/v1")


