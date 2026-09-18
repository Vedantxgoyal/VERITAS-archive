import asyncio

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.db.session import async_session_maker, engine
from app.models.user import User

logger = structlog.get_logger(__name__)


async def seed_admin(session: AsyncSession, email: str, password: str) -> bool:
    normalized_email = email.lower()
    result = await session.execute(select(User).where(User.email == normalized_email))
    if result.scalar_one_or_none() is not None:
        return False

    session.add(User(email=normalized_email, hashed_password=hash_password(password)))
    await session.commit()
    return True


async def main() -> None:
    configure_logging()
    settings = get_settings()
    settings.require_production_secrets()

    async with async_session_maker() as session:
        created = await seed_admin(session, settings.seed_admin_email, settings.seed_admin_password)

    await engine.dispose()
    logger.info("admin_seeded" if created else "admin_already_exists")


if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
