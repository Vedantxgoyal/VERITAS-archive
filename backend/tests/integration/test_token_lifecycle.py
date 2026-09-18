from datetime import UTC, datetime, timedelta

from fakeredis import FakeAsyncRedis
from httpx import AsyncClient, Response
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_redis
from app.core.config import get_settings
from app.core.security import hash_password
from app.main import app
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.services.tokens import purge_expired_refresh_tokens

EMAIL = "analyst@veritascorp.com"
PASSWORD = "correct-horse-battery"


async def _create_user(db_session: AsyncSession) -> User:
    user = User(email=EMAIL, hashed_password=hash_password(PASSWORD))
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def _login(client: AsyncClient) -> dict:
    response = await client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200
    return response.json()


async def _refresh(client: AsyncClient, refresh_token: str) -> Response:
    return await client.post("/auth/refresh", json={"refresh_token": refresh_token})


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_refresh_returns_a_working_new_token_pair(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)
    first = await _login(client)

    response = await _refresh(client, first["refresh_token"])

    assert response.status_code == 200
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert second["access_token"] != first["access_token"]
    me = await client.get("/auth/me", headers=_bearer(second["access_token"]))
    assert me.status_code == 200


async def test_refresh_token_is_stored_hashed(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)
    tokens = await _login(client)

    stored = (await db_session.execute(select(RefreshToken))).scalar_one()

    assert stored.token_hash != tokens["refresh_token"]
    assert tokens["refresh_token"] not in stored.token_hash


async def test_rotated_refresh_token_cannot_be_reused(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)
    first = await _login(client)
    await _refresh(client, first["refresh_token"])

    replay = await _refresh(client, first["refresh_token"])

    assert replay.status_code == 401


async def test_reuse_of_a_rotated_token_revokes_the_whole_family(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)
    first = await _login(client)
    second = (await _refresh(client, first["refresh_token"])).json()

    await _refresh(client, first["refresh_token"])
    legitimate_after_theft = await _refresh(client, second["refresh_token"])

    assert legitimate_after_theft.status_code == 401
    active = await db_session.execute(
        select(func.count()).select_from(RefreshToken).where(RefreshToken.revoked_at.is_(None))
    )
    assert active.scalar_one() == 0


async def test_unknown_refresh_token_is_rejected(client: AsyncClient) -> None:
    response = await _refresh(client, "definitely-not-issued")

    assert response.status_code == 401


async def test_expired_refresh_token_is_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)
    tokens = await _login(client)
    stored = (await db_session.execute(select(RefreshToken))).scalar_one()
    stored.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()

    response = await _refresh(client, tokens["refresh_token"])

    assert response.status_code == 401


async def test_refresh_is_rejected_after_user_is_deactivated(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _create_user(db_session)
    tokens = await _login(client)
    user.is_active = False
    await db_session.commit()

    response = await _refresh(client, tokens["refresh_token"])

    assert response.status_code == 401


async def test_refresh_is_rate_limited(client: AsyncClient) -> None:
    get_settings().refresh_rate_limit_attempts = 2
    try:
        statuses = [(await _refresh(client, "bogus")).status_code for _ in range(3)]
    finally:
        get_settings().refresh_rate_limit_attempts = 30

    assert statuses == [401, 401, 429]


async def test_logout_revokes_access_token_immediately(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)
    tokens = await _login(client)

    logout = await client.post("/auth/logout", json={}, headers=_bearer(tokens["access_token"]))
    after = await client.get("/auth/me", headers=_bearer(tokens["access_token"]))

    assert logout.status_code == 204
    assert after.status_code == 401


async def test_logout_with_refresh_token_kills_the_session_family(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)
    tokens = await _login(client)

    await client.post(
        "/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers=_bearer(tokens["access_token"]),
    )
    response = await _refresh(client, tokens["refresh_token"])

    assert response.status_code == 401


async def test_logout_leaves_other_sessions_untouched(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)
    session_a = await _login(client)
    session_b = await _login(client)

    await client.post(
        "/auth/logout",
        json={"refresh_token": session_a["refresh_token"]},
        headers=_bearer(session_a["access_token"]),
    )

    assert (await _refresh(client, session_b["refresh_token"])).status_code == 200
    assert (
        await client.get("/auth/me", headers=_bearer(session_b["access_token"]))
    ).status_code == 200


async def test_logout_requires_authentication(client: AsyncClient) -> None:
    response = await client.post("/auth/logout", json={})

    assert response.status_code == 401


async def test_denylist_entry_expires_with_the_token(
    client: AsyncClient, db_session: AsyncSession, fake_redis: FakeAsyncRedis
) -> None:
    await _create_user(db_session)
    tokens = await _login(client)
    await client.post("/auth/logout", json={}, headers=_bearer(tokens["access_token"]))

    keys = [key async for key in fake_redis.scan_iter("denylist:access:*")]

    assert len(keys) == 1
    assert 0 < await fake_redis.ttl(keys[0]) <= 15 * 60


async def test_revocation_check_fails_closed_when_redis_is_down(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)
    tokens = await _login(client)

    class BrokenRedis:
        async def exists(self, *args: object) -> int:
            raise RedisConnectionError("redis down")

    app.dependency_overrides[get_redis] = lambda: BrokenRedis()
    response = await client.get("/auth/me", headers=_bearer(tokens["access_token"]))

    assert response.status_code == 503


async def test_purge_removes_only_long_expired_tokens(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _create_user(db_session)
    now = datetime.now(UTC)
    for suffix, expires_at in (
        ("old", now - timedelta(days=3)),
        ("recent", now - timedelta(hours=1)),
        ("live", now + timedelta(days=1)),
    ):
        db_session.add(
            RefreshToken(
                user_id=user.id,
                family_id=user.id,
                token_hash=suffix.ljust(64, "0"),
                expires_at=expires_at,
            )
        )
    await db_session.commit()

    purged = await purge_expired_refresh_tokens(db_session)

    remaining = (await db_session.execute(select(RefreshToken.token_hash))).scalars().all()
    assert purged == 1
    assert sorted(hash_[:4] for hash_ in remaining) == ["live", "rece"]
