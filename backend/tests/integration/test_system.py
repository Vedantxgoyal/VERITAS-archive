from httpx import AsyncClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import OperationalError

from app.api.deps import get_redis
from app.db.session import get_db
from app.main import app


class BrokenRedis:
    async def ping(self) -> bool:
        raise RedisConnectionError("redis down")


async def test_liveness_needs_no_dependencies(client: AsyncClient) -> None:
    response = await client.get("/system/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readiness_reports_ok_when_dependencies_are_up(client: AsyncClient) -> None:
    response = await client.get("/system/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}


async def test_readiness_returns_503_when_redis_is_down(client: AsyncClient) -> None:
    app.dependency_overrides[get_redis] = lambda: BrokenRedis()

    response = await client.get("/system/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "checks": {"database": "ok", "redis": "unavailable"},
    }


async def test_readiness_returns_503_when_database_is_down(client: AsyncClient) -> None:
    class BrokenSession:
        async def execute(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("db down"))

    async def broken_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = broken_db

    response = await client.get("/system/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "checks": {"database": "unavailable", "redis": "ok"},
    }
