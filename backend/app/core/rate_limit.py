import time
import uuid
from collections.abc import Callable

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = structlog.get_logger(__name__)


class RateLimiter:
    def __init__(
        self,
        redis: Redis,
        prefix: str = "ratelimit",
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._redis = redis
        self._prefix = prefix
        self._clock = clock

    async def is_allowed(self, key: str, limit: int, window_seconds: int) -> bool:
        redis_key = f"{self._prefix}:{key}"
        now = self._clock()
        member = f"{now:.6f}:{uuid.uuid4().hex}"
        try:
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.zremrangebyscore(redis_key, 0, now - window_seconds)
                pipe.zadd(redis_key, {member: now})
                pipe.zcard(redis_key)
                pipe.expire(redis_key, window_seconds)
                _, _, count, _ = await pipe.execute()
        except RedisError:
            logger.error("rate_limiter_unavailable", key_prefix=self._prefix)
            return True
        return int(count) <= limit
