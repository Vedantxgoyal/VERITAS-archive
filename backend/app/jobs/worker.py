from typing import ClassVar

from arq.connections import RedisSettings

from app.core.config import get_settings

settings = get_settings()


class WorkerSettings:
    functions: ClassVar[list] = []
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
