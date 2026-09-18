from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rate_limiter, get_redis, get_token_claims
from app.core.config import get_settings
from app.core.metrics import AUTH_EVENTS
from app.core.rate_limit import RateLimiter
from app.core.security import TokenClaims, burn_password_check, verify_password
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, LogoutRequest, RefreshRequest, TokenResponse
from app.schemas.user import UserRead
from app.services.tokens import (
    InvalidRefreshTokenError,
    TokenPair,
    deny_access_token,
    issue_token_pair,
    revoke_refresh_token_family,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])
logger = structlog.get_logger(__name__)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _token_response(pair: TokenPair) -> TokenResponse:
    return TokenResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        expires_at=pair.access_expires_at,
        refresh_expires_at=pair.refresh_expires_at,
    )


def _rate_limited(window_seconds: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many attempts. Try again later.",
        headers={"Retry-After": str(window_seconds)},
    )


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect email or password",
    )


async def _within_login_rate_limit(limiter: RateLimiter, client_ip: str, email: str) -> bool:
    settings = get_settings()
    limit = settings.login_rate_limit_attempts
    window = settings.login_rate_limit_window_seconds
    ip_allowed = await limiter.is_allowed(f"login:ip:{client_ip}", limit, window)
    email_allowed = await limiter.is_allowed(f"login:email:{email}", limit, window)
    return ip_allowed and email_allowed


@router.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    credentials: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> TokenResponse:
    client_ip = _client_ip(request)
    settings = get_settings()

    if not await _within_login_rate_limit(limiter, client_ip, credentials.email):
        AUTH_EVENTS.labels("login_rate_limited").inc()
        logger.warning("login_rate_limited", client_ip=client_ip)
        raise _rate_limited(settings.login_rate_limit_window_seconds)

    result = await db.execute(select(User).where(User.email == credentials.email))
    user = result.scalar_one_or_none()

    if user is None:
        burn_password_check(credentials.password)
        AUTH_EVENTS.labels("login_failed").inc()
        logger.warning("login_failed", reason="unknown_user", client_ip=client_ip)
        raise _invalid_credentials()

    if not verify_password(credentials.password, user.hashed_password) or not user.is_active:
        AUTH_EVENTS.labels("login_failed").inc()
        logger.warning("login_failed", reason="rejected", user_id=str(user.id), client_ip=client_ip)
        raise _invalid_credentials()

    pair = await issue_token_pair(db, user)
    AUTH_EVENTS.labels("login_success").inc()
    logger.info("login_succeeded", user_id=str(user.id), client_ip=client_ip)
    return _token_response(pair)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    body: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> TokenResponse:
    client_ip = _client_ip(request)
    settings = get_settings()

    allowed = await limiter.is_allowed(
        f"refresh:ip:{client_ip}",
        settings.refresh_rate_limit_attempts,
        settings.refresh_rate_limit_window_seconds,
    )
    if not allowed:
        AUTH_EVENTS.labels("refresh_rate_limited").inc()
        raise _rate_limited(settings.refresh_rate_limit_window_seconds)

    try:
        user, pair = await rotate_refresh_token(db, body.refresh_token)
    except InvalidRefreshTokenError as exc:
        AUTH_EVENTS.labels("refresh_failed").inc()
        logger.warning("refresh_failed", reason=str(exc), client_ip=client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        ) from exc

    AUTH_EVENTS.labels("refresh_success").inc()
    logger.info("refresh_succeeded", user_id=str(user.id), client_ip=client_ip)
    return _token_response(pair)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    body: LogoutRequest,
    claims: Annotated[TokenClaims, Depends(get_token_claims)],
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> Response:
    await deny_access_token(redis, claims.jti, claims.expires_at)
    if body.refresh_token:
        await revoke_refresh_token_family(db, body.refresh_token, user.id)
    AUTH_EVENTS.labels("logout").inc()
    logger.info("logout", user_id=str(user.id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserRead)
async def read_current_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    return user
