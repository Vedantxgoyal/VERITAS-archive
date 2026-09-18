from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_password
from app.models.user import User
from scripts.seed_admin import seed_admin


async def test_seed_admin_creates_user_with_hashed_password(db_session: AsyncSession) -> None:
    created = await seed_admin(db_session, "Admin@VeritasCorp.com", "a-strong-password")

    user = (await db_session.execute(select(User))).scalar_one()
    assert created is True
    assert user.email == "admin@veritascorp.com"
    assert user.hashed_password != "a-strong-password"
    assert verify_password("a-strong-password", user.hashed_password)


async def test_seed_admin_is_idempotent(db_session: AsyncSession) -> None:
    await seed_admin(db_session, "admin@veritascorp.com", "first-password-1")
    created_again = await seed_admin(db_session, "ADMIN@veritascorp.com", "second-password-2")

    count = (await db_session.execute(select(func.count()).select_from(User))).scalar_one()
    user = (await db_session.execute(select(User))).scalar_one()
    assert created_again is False
    assert count == 1
    assert verify_password("first-password-1", user.hashed_password)
