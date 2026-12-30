import asyncio
import selectors
import sys
from collections.abc import AsyncGenerator

import pytest
from redis.asyncio import Redis

if sys.platform == "win32":
    def pytest_asyncio_loop_factories():
        return {"selector": lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())}

# use logical DB /1 for tests while development uses /0
TEST_REDIS_URL = "redis://localhost:16379/1"

@pytest.fixture
async def redis_client() -> AsyncGenerator[Redis]:
    client = Redis.from_url(
        TEST_REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
    )

    # safety guard: refuse to flush if accidentally pointed at development DB /0
    db_index = client.connection_pool.connection_kwargs.get("db", 0)
    if db_index == 0:
        await client.aclose()
        raise RuntimeError(
            "Refusing to run tests against Redis DB 0. Use a dedicated test DB(eg., /1)."
        )

    await client.flushdb()
    try:
        yield client
    finally:
        await client.flushdb()
        await client.aclose()
