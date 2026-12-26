"""Fail-closed Redis fixed-window rate limiting for sensitive operations."""
import hashlib

from fastapi import HTTPException
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import settings

redis_client = Redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_timeout=2,
    socket_connect_timeout=2,
)

_INCREMENT_WITH_EXPIRY = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


def enforce_rate_limit(
    scope: str,
    identity: str,
    limit: int,
    window_seconds: int = 60,
) -> None:
    """Allow at most limit operations per identity in a fixed Redis window."""
    if limit < 1 or window_seconds < 1:
        raise ValueError("Rate limit and window must be positive integers.")
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    key = f"sao:rate:{scope}:{digest}"
    try:
        count = int(redis_client.eval(_INCREMENT_WITH_EXPIRY, 1, key, window_seconds))
        if count > limit:
            ttl = max(1, int(redis_client.ttl(key)))
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Try again shortly.",
                headers={"Retry-After": str(ttl)},
            )
    except RedisError as exc:
        raise HTTPException(
            status_code=503,
            detail="Rate limiter is unavailable; retry the operation later.",
        ) from exc
