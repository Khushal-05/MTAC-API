import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text

from app.api.v1.api import api_router
from app.api.v1.endpoints.health import router as health_router
from app.core.config import settings
from app.core.rate_limiter import SlidingWindowRateLimiter
from app.db.redis import create_redis_client
from app.db.session import engine
from app.schemas.health import HealthResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    redis_client: Redis | None = None
    try:
        logger.info("Starting up: verifying database connection pool...")
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info("Database Connection verified.")

        redis_client = create_redis_client()
        await redis_client.ping()
        app.state.redis = redis_client
        app.state.rate_limiter = SlidingWindowRateLimiter(redis_client)
        logger.info("Redis Connection verified and pool initialized.")

        yield

    finally:
        try:
            if redis_client is not None:
                logger.info("Shutting Down: Closing redis connection pool...")
                await redis_client.aclose()
                logger.info("Redis connection pool closed.")
        finally:
            logger.info("Shutting Down: disposing database engine...")
            await engine.dispose()
            logger.info("Database engine disposed cleanly.")


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.include_router(health_router, prefix="/api/v1")
app.include_router(api_router, prefix="/api/v1")


@app.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    return HealthResponse(
        status="healthy", app_name=settings.app_name, environment=settings.environment
    )
