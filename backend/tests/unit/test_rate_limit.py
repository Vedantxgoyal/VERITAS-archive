import pytest
from fakeredis import FakeAsyncRedis, FakeServer
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.rate_limit import RateLimiter


@pytest.fixture
async def redis():
    client = FakeAsyncRedis(server=FakeServer(), decode_responses=True)
    yield client
    await client.aclose()


async def test_allows_up_to_limit_then_blocks(redis) -> None:
    limiter = RateLimiter(redis)

    results = [await limiter.is_allowed("k", limit=3, window_seconds=60) for _ in range(5)]

    assert results == [True, True, True, False, False]


async def test_keys_are_counted_independently(redis) -> None:
    limiter = RateLimiter(redis)

    await limiter.is_allowed("a", limit=1, window_seconds=60)

    assert not await limiter.is_allowed("a", limit=1, window_seconds=60)
    assert await limiter.is_allowed("b", limit=1, window_seconds=60)


async def test_window_slides_instead_of_resetting_at_fixed_boundaries(redis) -> None:
    now = [1000.0]
    limiter = RateLimiter(redis, clock=lambda: now[0])

    now[0] = 1059.0
    assert await limiter.is_allowed("k", limit=2, window_seconds=60)
    assert await limiter.is_allowed("k", limit=2, window_seconds=60)
    now[0] = 1061.0
    assert not await limiter.is_allowed("k", limit=2, window_seconds=60)


async def test_attempts_are_allowed_again_once_they_leave_the_window(redis) -> None:
    now = [1000.0]
    limiter = RateLimiter(redis, clock=lambda: now[0])

    for _ in range(3):
        await limiter.is_allowed("k", limit=2, window_seconds=60)
    now[0] = 1061.0

    assert await limiter.is_allowed("k", limit=2, window_seconds=60)


async def test_fails_open_when_redis_is_unavailable() -> None:
    class BrokenRedis:
        def pipeline(self, *args, **kwargs):
            raise RedisConnectionError("redis down")

    limiter = RateLimiter(BrokenRedis())

    assert await limiter.is_allowed("k", limit=1, window_seconds=60)
