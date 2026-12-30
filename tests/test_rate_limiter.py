import asyncio
from unittest.mock import AsyncMock

import pytest
from redis.asyncio import Redis

from app.core.rate_limiter import (
    LOGIN_RATE_LIMIT_POLICY,
    RateLimitPolicy,
    SlidingWindowRateLimiter,
    build_rate_limit_key,
)


# ============ Policy & Identifier validation tests =============
@pytest.mark.parametrize(
    ("max_requests", "window_seconds"),
    [
        (0, 60),
        (-1, 60),
        (5, 0),
        (5, -60),
        (True, 60),
        (5, False),
    ],
)
def test_invalid_policy_raises_value_error(
    max_requests: int | bool, window_seconds: int | bool
) -> None:
    with pytest.raises(ValueError):
        RateLimitPolicy(max_requests=max_requests, window_seconds=window_seconds)


@pytest.mark.parametrize(
    "invalid_identifier",
    [
        "",
        "   ",
        "not-an-ip",
        "192.168.1.999",
        "192.168.1.1:8000",
        "user@example.com",
        "192.168.1.1;FLUSHALL",
    ],
)
def test_invalid_identifier_raises_value_error(invalid_identifier: str) -> None:
    with pytest.raises(ValueError):
        build_rate_limit_key(scope="login", identifier=invalid_identifier)


# ==================== Sliding window behavior tests =====================


async def test_first_fifth_and_sixth_requests(redis_client: Redis) -> None:
    limiter = SlidingWindowRateLimiter(redis_client)
    client_ip = "203.0.113.10"

    # 1st request -> allowed
    first = await limiter.check_and_record(
        scope="login",
        identifier=client_ip,
        policy=LOGIN_RATE_LIMIT_POLICY,
    )

    assert first.allowed is True
    assert first.remaining == 4
    assert first.retry_after_seconds == 0

    # 2nd to 4th requests -> allowed
    for _ in range(3):
        res = await limiter.check_and_record(
            scope="login",
            identifier=client_ip,
            policy=LOGIN_RATE_LIMIT_POLICY,
        )
        assert res.allowed is True

    # 5th request -> allowed
    fifth = await limiter.check_and_record(
        scope="login",
        identifier=client_ip,
        policy=LOGIN_RATE_LIMIT_POLICY,
    )

    assert fifth.allowed is True
    assert fifth.remaining == 0
    assert fifth.retry_after_seconds == 0

    # 6th request -> rejected
    sixth = await limiter.check_and_record(
        scope="login",
        identifier=client_ip,
        policy=LOGIN_RATE_LIMIT_POLICY,
    )

    assert sixth.allowed is False
    assert sixth.remaining == 0
    assert 1 < sixth.retry_after_seconds <= 60


async def test_different_ip_has_independent_limit(redis_client: Redis) -> None:
    limiter = SlidingWindowRateLimiter(redis_client)
    ip_a = "203.0.113.1"
    ip_b = "2001:db8::1"

    # exhaust limit for ip_a
    for _ in range(5):
        res = await limiter.check_and_record(
            scope="login",
            identifier=ip_a,
            policy=LOGIN_RATE_LIMIT_POLICY,
        )
        assert res.allowed is True

    blocked_a = await limiter.check_and_record(
        scope="login",
        identifier=ip_a,
        policy=LOGIN_RATE_LIMIT_POLICY,
    )
    assert blocked_a.allowed is False

    # ip_b still has its full independent limit quota
    allowed_b = await limiter.check_and_record(
        scope="login",
        identifier=ip_b,
        policy=LOGIN_RATE_LIMIT_POLICY,
    )
    assert allowed_b.allowed is True
    assert allowed_b.remaining == 4


async def test_expired_oldest_entry_allows_request_again(redis_client: Redis) -> None:
    limiter = SlidingWindowRateLimiter(redis_client)
    short_policy = RateLimitPolicy(max_requests=2, window_seconds=1)
    client_ip = "203.0.113.20"

    assert (
        await limiter.check_and_record(
            scope="login", identifier=client_ip, policy=short_policy
        )
    ).allowed is True

    assert (
        await limiter.check_and_record(
            scope="login", identifier=client_ip, policy=short_policy
        )
    ).allowed is True

    assert (
        await limiter.check_and_record(
            scope="login", identifier=client_ip, policy=short_policy
        )
    ).allowed is False

    # wait for 1-second window so the oldest entry expires
    await asyncio.sleep(1.05)

    after_expiry = await limiter.check_and_record(
        scope="login", identifier=client_ip, policy=short_policy
    )
    assert after_expiry.allowed is True
    assert after_expiry.remaining == 1


async def test_same_millisecond_requests_counted_independently(redis_client: Redis) -> None:
    limiter = SlidingWindowRateLimiter(redis_client)
    client_ip = "203.0.113.30"
    key = build_rate_limit_key(scope="login", identifier=client_ip)

    # pre-seed 4 entries with the exact same millisecond score
    now_sec, now_usec = await redis_client.time()
    fixed_ms = (now_sec * 1000) + (now_usec // 1000)
    await redis_client.zadd(
        key,
        {
            f"{fixed_ms}:a": fixed_ms,
            f"{fixed_ms}:b": fixed_ms,
            f"{fixed_ms}:c": fixed_ms,
            f"{fixed_ms}:d": fixed_ms,
        },
    )

    # 5th request in the same millisecond must not overwrite existing members
    fifth = await limiter.check_and_record(
        scope="login",
        identifier=client_ip,
        policy=LOGIN_RATE_LIMIT_POLICY,
    )
    assert fifth.allowed is True
    assert fifth.remaining == 0
    assert await redis_client.zcard(key) == 5

    # 6th request -> rejected
    sixth = await limiter.check_and_record(
        scope="login",
        identifier=client_ip,
        policy=LOGIN_RATE_LIMIT_POLICY,
    )
    assert sixth.allowed is False


async def test_concurrent_requests_never_exceed_limit(redis_client: Redis) -> None:
    limiter = SlidingWindowRateLimiter(redis_client)
    client_ip = "203.0.113.40"

    # 15 concurrent requests simultaneously for a limit of 5
    tasks = [
        limiter.check_and_record(
            scope="login",
            identifier=client_ip,
            policy=LOGIN_RATE_LIMIT_POLICY,
        )
        for _ in range(15)
    ]
    results = await asyncio.gather(*tasks)

    allowed_count = sum(1 for r in results if r.allowed)
    rejected_count = sum(1 for r in results if not r.allowed)

    assert allowed_count == 5
    assert rejected_count == 10


@pytest.mark.parametrize(
    ("retry_after_ms", "expected_seconds"),
    [
        (1, 1),
        (1000, 1),
        (1001, 2),
    ],
)
async def test_retry_after_rounds_up_to_seconds(
    redis_client: Redis,
    retry_after_ms: int,
    expected_seconds: int,
) -> None:
    limiter = SlidingWindowRateLimiter(redis_client)
    limiter._script = AsyncMock(return_value=[0, 0, retry_after_ms])

    result = await limiter.check_and_record(
        scope="login",
        identifier="203.0.113.50",
        policy=LOGIN_RATE_LIMIT_POLICY,
    )

    assert result.allowed is False
    assert result.remaining == 0
    assert result.retry_after_seconds == expected_seconds
