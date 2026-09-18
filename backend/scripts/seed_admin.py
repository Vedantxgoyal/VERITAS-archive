import asyncio

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import async_session_maker
from app.models.user import User


async def seed_admin() -> None:
    settings = get_settings()

    async with async_session_maker() as session:
        result = await session.execute(select(User).where(User.email == settings.seed_admin_email))
        existing = result.scalar_one_or_none()

        if existing is not None:
            print(f"Admin user already exists: {settings.seed_admin_email}")
            return

        admin = User(
            email=settings.seed_admin_email,
            hashed_password=hash_password(settings.seed_admin_password),
        )
        session.add(admin)
        await session.commit()
        print(f"Created admin user: {settings.seed_admin_email}")


if __name__ == "__main__":
    asyncio.run(seed_admin(), loop_factory=asyncio.SelectorEventLoop)
