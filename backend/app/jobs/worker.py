from collections.abc import Callable, Coroutine
from typing import Any, ClassVar

from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()

HEALTH_CHECK_INTERVAL_SECONDS = 30


async def ping(ctx: dict[str, Any]) -> str:
    return "pong"


async def on_startup(ctx: dict[str, Any]) -> None:
    configure_logging()
    settings.require_production_secrets()


class WorkerSettings:
    functions: ClassVar[list[Callable[..., Coroutine[Any, Any, Any]]]] = [ping]
    on_startup = on_startup
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    health_check_interval = HEALTH_CHECK_INTERVAL_SECONDS
