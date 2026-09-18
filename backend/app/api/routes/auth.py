from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rate_limiter
from app.core.config import get_settings
from app.core.rate_limit import RateLimiter
from app.core.security import burn_password_check, create_access_token, verify_password
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserRead

router = APIRouter(prefix="/auth", tags=["auth"])
logger = structlog.get_logger(__name__)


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
    client_ip = request.client.host if request.client else "unknown"

    if not await _within_login_rate_limit(limiter, client_ip, credentials.email):
        logger.warning("login_rate_limited", client_ip=client_ip)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Try again later.",
            headers={"Retry-After": str(get_settings().login_rate_limit_window_seconds)},
        )

    result = await db.execute(select(User).where(User.email == credentials.email))
    user = result.scalar_one_or_none()

    if user is None:
        burn_password_check(credentials.password)
        logger.warning("login_failed", reason="unknown_user", client_ip=client_ip)
        raise _invalid_credentials()

    if not verify_password(credentials.password, user.hashed_password) or not user.is_active:
        logger.warning("login_failed", reason="rejected", user_id=str(user.id), client_ip=client_ip)
        raise _invalid_credentials()

    token, expires_at = create_access_token(subject=str(user.id))
    logger.info("login_succeeded", user_id=str(user.id), client_ip=client_ip)
    return TokenResponse(access_token=token, expires_at=expires_at)


@router.get("/me", response_model=UserRead)
async def read_current_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    return user


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect email or password",
    )
