from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_redis
from app.db.session import get_db
from app.schemas.system import CheckStatus, LivenessResponse, ReadinessResponse
from app.services.health import check_database, check_redis

router = APIRouter(prefix="/system", tags=["system"])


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
        "database": await check_database(db),
        "redis": await check_redis(redis),
    }
    if all(value == "ok" for value in checks.values()):
        return ReadinessResponse(status="ok", checks=checks)

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="degraded", checks=checks)
