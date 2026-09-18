import uuid
from typing import Annotated

import structlog
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import RateLimiter
from app.core.redis import get_redis_client
from app.core.security import TokenClaims, TokenError, decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.services.tokens import is_access_token_denied

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
logger = structlog.get_logger(__name__)


def get_redis() -> Redis:
    return get_redis_client()


def get_rate_limiter(redis: Annotated[Redis, Depends(get_redis)]) -> RateLimiter:
    return RateLimiter(redis)


def _credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_token_claims(
    token: Annotated[str, Depends(oauth2_scheme)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> TokenClaims:
    try:
        claims = decode_access_token(token)
    except TokenError as exc:
        raise _credentials_exception() from exc

    try:
        denied = await is_access_token_denied(redis, claims.jti)
    except RedisError as exc:
        logger.error("revocation_check_unavailable")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication temporarily unavailable",
        ) from exc

    if denied:
        raise _credentials_exception()
    return claims


async def get_current_user(
    claims: Annotated[TokenClaims, Depends(get_token_claims)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    try:
        user_id = uuid.UUID(claims.subject)
    except ValueError as exc:
        raise _credentials_exception() from exc

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise _credentials_exception()
    return user
