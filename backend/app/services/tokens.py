import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
from redis.asyncio import Redis
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.metrics import AUTH_EVENTS
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User

logger = structlog.get_logger(__name__)

DENYLIST_PREFIX = "denylist:access"


class InvalidRefreshTokenError(Exception):
    pass


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    access_expires_at: datetime
    refresh_expires_at: datetime


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def issue_token_pair(
    db: AsyncSession, user: User, family_id: uuid.UUID | None = None
) -> TokenPair:
    settings = get_settings()
    access = create_access_token(subject=str(user.id))
    refresh_token = generate_refresh_token()
    refresh_expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)

    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=family_id or uuid.uuid4(),
            token_hash=hash_refresh_token(refresh_token),
            expires_at=refresh_expires_at,
        )
    )
    await db.commit()

    return TokenPair(
        access_token=access.token,
        refresh_token=refresh_token,
        access_expires_at=access.expires_at,
        refresh_expires_at=refresh_expires_at,
    )


async def rotate_refresh_token(db: AsyncSession, presented_token: str) -> tuple[User, TokenPair]:
    result = await db.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(presented_token))
        .with_for_update()
    )
    stored = result.scalar_one_or_none()
    if stored is None:
        raise InvalidRefreshTokenError("unknown refresh token")

    if stored.revoked_at is not None:
        await revoke_family(db, stored.family_id)
        AUTH_EVENTS.labels("refresh_reuse_detected").inc()
        logger.warning("refresh_token_reuse_detected", family_id=str(stored.family_id))
        raise InvalidRefreshTokenError("refresh token reuse detected")

    if _as_utc(stored.expires_at) <= datetime.now(UTC):
        raise InvalidRefreshTokenError("refresh token expired")

    user = await db.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise InvalidRefreshTokenError("user unavailable")

    stored.revoked_at = datetime.now(UTC)
    await db.flush()
    return user, await issue_token_pair(db, user, family_id=stored.family_id)


async def revoke_family(db: AsyncSession, family_id: uuid.UUID) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()


async def revoke_refresh_token_family(
    db: AsyncSession, presented_token: str, user_id: uuid.UUID
) -> None:
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(presented_token),
            RefreshToken.user_id == user_id,
        )
    )
    stored = result.scalar_one_or_none()
    if stored is not None:
        await revoke_family(db, stored.family_id)


async def deny_access_token(redis: Redis, jti: str, expires_at: datetime) -> None:
    remaining = int((_as_utc(expires_at) - datetime.now(UTC)).total_seconds())
    if remaining > 0:
        await redis.set(f"{DENYLIST_PREFIX}:{jti}", "1", ex=remaining)


async def is_access_token_denied(redis: Redis, jti: str) -> bool:
    return bool(await redis.exists(f"{DENYLIST_PREFIX}:{jti}"))


async def purge_expired_refresh_tokens(db: AsyncSession, retention_days: int = 1) -> int:
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    result = await db.execute(delete(RefreshToken).where(RefreshToken.expires_at < cutoff))
    await db.commit()
    return int(getattr(result, "rowcount", 0) or 0)
