import pytest
from fastapi import HTTPException
from redis.exceptions import RedisError

from app.core import rate_limit


class FakeRedis:
    def __init__(self, count=1, error=None):
        self.count = count
        self.error = error
        self.key = None
        self.ttl_value = 17

    def eval(self, script, key_count, key, window):
        self.key = key
        assert key_count == 1
        assert window == 60
        if self.error:
            raise self.error
        return self.count

    def ttl(self, key):
        assert key == self.key
        return self.ttl_value


def test_rate_limiter_allows_request_under_limit(monkeypatch):
    fake = FakeRedis(count=3)
    monkeypatch.setattr(rate_limit, "redis_client", fake)

    rate_limit.enforce_rate_limit("payment-intent", "org-123:user-456", 5)

    assert fake.key.startswith("sao:rate:payment-intent:")
    assert "org-123" not in fake.key
    assert "user-456" not in fake.key


def test_rate_limiter_rejects_excess_requests_with_retry_after(monkeypatch):
    fake = FakeRedis(count=6)
    monkeypatch.setattr(rate_limit, "redis_client", fake)

    with pytest.raises(HTTPException) as error:
        rate_limit.enforce_rate_limit("payment-intent", "org:user", 5)

    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"] == "17"


def test_rate_limiter_fails_closed_when_redis_is_unavailable(monkeypatch):
    fake = FakeRedis(error=RedisError("connection unavailable"))
    monkeypatch.setattr(rate_limit, "redis_client", fake)

    with pytest.raises(HTTPException) as error:
        rate_limit.enforce_rate_limit("provider-attempt", "org:user", 3)

    assert error.value.status_code == 503


@pytest.mark.parametrize("limit,window", [(0, 60), (5, 0), (-1, 60)])
def test_rate_limiter_rejects_invalid_configuration(limit, window):
    with pytest.raises(ValueError):
        rate_limit.enforce_rate_limit("test", "identity", limit, window)
