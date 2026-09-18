import asyncio

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.metrics import DEPENDENCY_UP
from app.schemas.system import CheckStatus

logger = structlog.get_logger(__name__)

DEPENDENCY_TIMEOUT_SECONDS = 3


async def check_database(db: AsyncSession) -> CheckStatus:
    try:
        async with asyncio.timeout(DEPENDENCY_TIMEOUT_SECONDS):
            await db.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError):
        logger.error("readiness_check_failed", dependency="database")
        DEPENDENCY_UP.labels("database").set(0)
        return "unavailable"
    DEPENDENCY_UP.labels("database").set(1)
    return "ok"


async def check_redis(redis: Redis) -> CheckStatus:
    try:
        async with asyncio.timeout(DEPENDENCY_TIMEOUT_SECONDS):
            await redis.ping()
    except (RedisError, OSError, TimeoutError):
        logger.error("readiness_check_failed", dependency="redis")
        DEPENDENCY_UP.labels("redis").set(0)
        return "unavailable"
    DEPENDENCY_UP.labels("redis").set(1)
    return "ok"
