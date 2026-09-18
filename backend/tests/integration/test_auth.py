from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.models.user import User

EMAIL = "analyst@veritascorp.com"
PASSWORD = "correct-horse-battery"


async def _create_user(db_session: AsyncSession, is_active: bool = True) -> User:
    user = User(email=EMAIL, hashed_password=hash_password(PASSWORD), is_active=is_active)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def _login(client: AsyncClient, email: str = EMAIL, password: str = PASSWORD):
    return await client.post("/auth/login", json={"email": email, "password": password})


async def test_login_with_correct_credentials_returns_token(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)

    response = await _login(client)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["refresh_expires_at"] > body["expires_at"]


async def test_login_is_case_insensitive_on_email(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)

    response = await _login(client, email="Analyst@VeritasCorp.com")

    assert response.status_code == 200


async def test_login_with_wrong_password_is_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)

    response = await _login(client, password="wrong-password")

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


async def test_login_with_unknown_email_returns_same_error_as_wrong_password(
    client: AsyncClient,
) -> None:
    response = await _login(client, email="nobody@veritascorp.com")

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


async def test_login_with_inactive_user_is_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session, is_active=False)

    response = await _login(client)

    assert response.status_code == 401


async def test_login_rejects_oversized_password_without_error(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)

    response = await _login(client, password="x" * 100)

    assert response.status_code == 401


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "password": "x"},
        {"email": EMAIL, "password": ""},
        {"email": EMAIL, "password": "x" * 129},
        {"email": EMAIL},
    ],
)
async def test_login_validates_request_body(client: AsyncClient, payload: dict) -> None:
    response = await client.post("/auth/login", json=payload)

    assert response.status_code == 422


async def test_login_is_rate_limited_after_too_many_attempts(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    settings = get_settings()
    settings.login_rate_limit_attempts = 3
    await _create_user(db_session)

    statuses = [(await _login(client, password="wrong")).status_code for _ in range(3)]
    blocked = await _login(client)

    assert statuses == [401, 401, 401]
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == str(settings.login_rate_limit_window_seconds)


async def test_me_endpoint_returns_current_user_with_valid_token(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session)
    token = (await _login(client)).json()["access_token"]

    response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json()["email"] == EMAIL
    assert "hashed_password" not in response.json()


async def test_me_endpoint_rejects_missing_token(client: AsyncClient) -> None:
    response = await client.get("/auth/me")

    assert response.status_code == 401


async def test_me_endpoint_rejects_garbage_token(client: AsyncClient) -> None:
    response = await client.get("/auth/me", headers={"Authorization": "Bearer not-a-real-token"})

    assert response.status_code == 401


async def test_me_endpoint_rejects_expired_token(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _create_user(db_session)
    token = create_access_token(str(user.id), expires_delta=timedelta(seconds=-5)).token

    response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


async def test_me_endpoint_rejects_token_for_deactivated_user(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _create_user(db_session)
    token = create_access_token(str(user.id)).token
    user.is_active = False
    await db_session.commit()

    response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


async def test_me_endpoint_rejects_token_with_non_uuid_subject(client: AsyncClient) -> None:
    token = create_access_token("not-a-uuid").token

    response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
