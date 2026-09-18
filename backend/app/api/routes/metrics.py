from typing import Annotated

from fastapi import APIRouter, Depends, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_redis
from app.db.session import get_db
from app.services.health import check_database, check_redis

router = APIRouter(include_in_schema=False)


@router.get("/metrics")
async def metrics(
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> Response:
    await check_database(db)
    await check_redis(redis)
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
