import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.user import User

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _create_user(db_session: AsyncSession, email: str, password: str) -> User:
    user = User(email=email, hashed_password=hash_password(password))
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def test_login_with_correct_credentials_returns_token(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session, "analyst@veritascorp.com", "correct-horse-battery")

    response = await client.post(
        "/auth/login",
        json={"email": "analyst@veritascorp.com", "password": "correct-horse-battery"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


async def test_login_with_wrong_password_is_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session, "analyst@veritascorp.com", "correct-horse-battery")

    response = await client.post(
        "/auth/login",
        json={"email": "analyst@veritascorp.com", "password": "wrong-password"},
    )

    assert response.status_code == 401


async def test_login_with_unknown_email_is_rejected(client: AsyncClient) -> None:
    response = await client.post(
        "/auth/login",
        json={"email": "nobody@veritascorp.com", "password": "irrelevant"},
    )

    assert response.status_code == 401


async def test_me_endpoint_returns_current_user_with_valid_token(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user(db_session, "analyst@veritascorp.com", "correct-horse-battery")

    login_response = await client.post(
        "/auth/login",
        json={"email": "analyst@veritascorp.com", "password": "correct-horse-battery"},
    )
    token = login_response.json()["access_token"]

    response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json()["email"] == "analyst@veritascorp.com"


async def test_me_endpoint_rejects_missing_token(client: AsyncClient) -> None:
    response = await client.get("/auth/me")

    assert response.status_code == 401


async def test_me_endpoint_rejects_garbage_token(client: AsyncClient) -> None:
    response = await client.get("/auth/me", headers={"Authorization": "Bearer not-a-real-token"})

    assert response.status_code == 401
