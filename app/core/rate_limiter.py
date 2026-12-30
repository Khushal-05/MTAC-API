import ipaddress
import uuid
from dataclasses import dataclass

from redis.asyncio import Redis

# Atomic Sliding window log script using Redis server TIME
SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local max_requests = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local unique_id = ARGV[3]

-- Use Redis server time to avoid clock skew across API workers
local time = redis.call('TIME')
local now_ms = (tonumber(time[1]) * 1000) + math.floor(tonumber(time[2]) / 1000)
local window_start = now_ms - window_ms

-- 1. Remove expired timestamps outside the current window
redis.call('ZREMRANGEBYSCORE', key, '-inf', window_start)

-- 2. Count active requests in the window
local current_count = redis.call('ZCARD', key)

if current_count >= max_requests then
    -- fetch oldest timestamp to compute accurate Retry-After duration
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local retry_after_ms = 0
    if oldest[2] then
        retry_after_ms = math.max(0, (tonumber(oldest[2]) + window_ms) - now_ms)
    end
    return {0, 0, retry_after_ms}
end

-- 3. Record this request with a unique member so same-millisecond hits don't collide
local member = tostring(now_ms) .. ':' .. unique_id
redis.call('ZADD', key, now_ms, member)

-- 4. Set key TTL to window duration so inactive keys self-clean
redis.call('PEXPIRE', key, window_ms)

local remaining = max_requests - (current_count + 1)
return {1, remaining, 0}
"""


@dataclass(frozen=True)
class RateLimitPolicy:
    max_requests: int
    window_seconds: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.max_requests, bool)
            or not isinstance(self.max_requests, int)
            or self.max_requests <= 0
        ):
            raise ValueError("max_requests must be a positive integer")

        if (
            isinstance(self.window_seconds, bool)
            or not isinstance(self.window_seconds, int)
            or self.window_seconds <= 0
        ):
            raise ValueError("window_seconds must be a positive integer")


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after_seconds: int


# predefined policy for login attempts (5 requests per 60 seconds)
LOGIN_RATE_LIMIT_POLICY = RateLimitPolicy(max_requests=5, window_seconds=60)


def build_rate_limit_key(scope: str, identifier: str) -> str:
    """Generate a validated, namespaced Redis key for IP-based rate limiting."""
    if not isinstance(scope, str) or not isinstance(identifier, str):
        raise ValueError("Rate limit scope and identifier must be strings")

    clean_scope = scope.strip()
    if not clean_scope:
        raise ValueError("Rate limit scope cannot be empty")
    if ":" in clean_scope or any(ch.isspace() for ch in clean_scope):
        raise ValueError("Rate limit scope cannot contain colons or whitespace")

    try:
        parsed_ip = ipaddress.ip_address(identifier.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid IP address identifier: {identifier!r}") from exc

    return f"rate_limit:{clean_scope}:{parsed_ip.compressed}"


class SlidingWindowRateLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis
        self._script = self._redis.register_script(SLIDING_WINDOW_LUA)

    async def check_and_record(
        self,
        *,
        scope: str,
        identifier: str,
        policy: RateLimitPolicy,
    ) -> RateLimitResult:
        key = build_rate_limit_key(scope=scope, identifier=identifier)
        window_ms = policy.window_seconds * 1000
        unique_id = uuid.uuid4().hex

        allowed_int, remaining, retry_after_ms = await self._script(
            keys=[key],
            args=[policy.max_requests, window_ms, unique_id],
        )

        # Round up milliseconds to whole seconds for HTTP Retry-After headers
        retry_after_seconds = (int(retry_after_ms) + 999) // 1000 if not allowed_int else 0

        return RateLimitResult(
            allowed=bool(allowed_int),
            remaining=int(remaining),
            retry_after_seconds=retry_after_seconds,
        )
