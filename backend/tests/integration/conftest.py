import os
from collections.abc import AsyncGenerator, Iterator

import pytest
import pytest_asyncio
from fakeredis import FakeAsyncRedis, FakeServer
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.api.deps import get_redis
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")


@pytest_asyncio.fixture
async def engine() -> AsyncGenerator[AsyncEngine, None]:
    is_sqlite = TEST_DATABASE_URL.startswith("sqlite")
    test_engine = create_async_engine(TEST_DATABASE_URL, poolclass=None if is_sqlite else NullPool)
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    yield test_engine

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await test_engine.dispose()


@pytest_asyncio.fixture
async def db_session(engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        yield session


@pytest_asyncio.fixture
async def fake_redis() -> AsyncGenerator[FakeAsyncRedis, None]:
    redis = FakeAsyncRedis(server=FakeServer(), decode_responses=True)
    yield redis
    await redis.aclose()


@pytest.fixture
def override_dependencies(db_session: AsyncSession, fake_redis: FakeAsyncRedis) -> Iterator[None]:
    async def _get_db_override() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _get_db_override
    app.dependency_overrides[get_redis] = lambda: fake_redis
    yield
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(override_dependencies: None) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app, client=("203.0.113.7", 50000))
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


@pytest.fixture(autouse=True)
def restore_rate_limit_settings() -> Iterator[None]:
    settings = get_settings()
    original = (settings.login_rate_limit_attempts, settings.login_rate_limit_window_seconds)
    yield
    settings.login_rate_limit_attempts, settings.login_rate_limit_window_seconds = original
