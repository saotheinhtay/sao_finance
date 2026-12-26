import hashlib

import pytest
from fastapi import HTTPException
from redis.exceptions import RedisError

from app.core import rate_limit


class FakeRedis:
    def __init__(self, count=1, ttl=23, error=None):
        self.count = count
        self.ttl_value = ttl
        self.error = error
        self.eval_args = None
        self.ttl_key = None

    def eval(self, script, numkeys, key, window):
        self.eval_args = (script, numkeys, key, window)
        if self.error:
            raise self.error
        return self.count

    def ttl(self, key):
        self.ttl_key = key
        if self.error:
            raise self.error
        return self.ttl_value


def test_rate_limit_uses_atomic_increment_and_hashed_identity(monkeypatch):
    fake = FakeRedis(count=1)
    monkeypatch.setattr(rate_limit, "redis_client", fake)

    rate_limit.enforce_rate_limit("payment-intent-create", "tenant:user", 10)

    script, numkeys, key, window = fake.eval_args
    assert "redis.call('INCR', KEYS[1])" in script
    assert "redis.call('EXPIRE', KEYS[1], ARGV[1])" in script
    assert numkeys == 1
    assert key == "sao:rate:payment-intent-create:" + hashlib.sha256(
        b"tenant:user"
    ).hexdigest()
    assert "tenant:user" not in key
    assert window == 60


def test_rate_limit_rejects_over_limit_with_retry_after(monkeypatch):
    fake = FakeRedis(count=4, ttl=17)
    monkeypatch.setattr(rate_limit, "redis_client", fake)

    with pytest.raises(HTTPException) as exc:
        rate_limit.enforce_rate_limit("provider-attempt-create", "tenant:user", 3)

    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"] == "17"
    assert fake.ttl_key == fake.eval_args[2]


def test_rate_limit_uses_minimum_retry_after_when_ttl_is_missing(monkeypatch):
    fake = FakeRedis(count=2, ttl=-1)
    monkeypatch.setattr(rate_limit, "redis_client", fake)

    with pytest.raises(HTTPException) as exc:
        rate_limit.enforce_rate_limit("scope", "identity", 1)

    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"] == "1"


@pytest.mark.parametrize("limit,window", [(0, 60), (-1, 60), (1, 0), (1, -5)])
def test_rate_limit_rejects_invalid_configuration(limit, window):
    with pytest.raises(ValueError):
        rate_limit.enforce_rate_limit("scope", "identity", limit, window)


def test_rate_limit_fails_closed_when_redis_is_unavailable(monkeypatch):
    fake = FakeRedis(error=RedisError("connection failed"))
    monkeypatch.setattr(rate_limit, "redis_client", fake)

    with pytest.raises(HTTPException) as exc:
        rate_limit.enforce_rate_limit("scope", "identity", 5)

    assert exc.value.status_code == 503
