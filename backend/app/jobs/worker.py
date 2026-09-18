from collections.abc import Callable, Coroutine
from typing import Any, ClassVar

import structlog
from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import async_session_maker, engine
from app.services.tokens import purge_expired_refresh_tokens

settings = get_settings()
logger = structlog.get_logger(__name__)

HEALTH_CHECK_INTERVAL_SECONDS = 30
PURGE_HOUR_UTC = 3


async def ping(ctx: dict[str, Any]) -> str:
    return "pong"


async def purge_refresh_tokens(ctx: dict[str, Any]) -> int:
    async with async_session_maker() as session:
        purged = await purge_expired_refresh_tokens(session)
    logger.info("refresh_tokens_purged", count=purged)
    return purged


async def on_startup(ctx: dict[str, Any]) -> None:
    configure_logging()
    settings.require_production_secrets()


async def on_shutdown(ctx: dict[str, Any]) -> None:
    await engine.dispose()


class WorkerSettings:
    functions: ClassVar[list[Callable[..., Coroutine[Any, Any, Any]]]] = [ping]
    cron_jobs: ClassVar[list[Any]] = [cron(purge_refresh_tokens, hour=PURGE_HOUR_UTC, minute=0)]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    health_check_interval = HEALTH_CHECK_INTERVAL_SECONDS
