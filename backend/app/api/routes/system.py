import asyncio
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Response, status
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_redis
from app.db.session import get_db
from app.schemas.system import CheckStatus, LivenessResponse, ReadinessResponse

router = APIRouter(prefix="/system", tags=["system"])
logger = structlog.get_logger(__name__)

DEPENDENCY_TIMEOUT_SECONDS = 3


async def _check_database(db: AsyncSession) -> CheckStatus:
    try:
        async with asyncio.timeout(DEPENDENCY_TIMEOUT_SECONDS):
            await db.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError):
        logger.error("readiness_check_failed", dependency="database")
        return "unavailable"
    return "ok"


async def _check_redis(redis: Redis) -> CheckStatus:
    try:
        async with asyncio.timeout(DEPENDENCY_TIMEOUT_SECONDS):
            await redis.ping()
    except (RedisError, OSError, TimeoutError):
        logger.error("readiness_check_failed", dependency="redis")
        return "unavailable"
    return "ok"


@router.get("/live", response_model=LivenessResponse)
async def live() -> LivenessResponse:
    return LivenessResponse()


@router.get("/health", response_model=ReadinessResponse)
async def health(
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> ReadinessResponse:
    checks: dict[str, CheckStatus] = {
        "database": await _check_database(db),
        "redis": await _check_redis(redis),
    }
    if all(value == "ok" for value in checks.values()):
        return ReadinessResponse(status="ok", checks=checks)

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="degraded", checks=checks)
