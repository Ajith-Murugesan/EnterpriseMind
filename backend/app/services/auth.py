import hmac
import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.permissions import RoleName
from app.core.security import (
    create_access_token,
    create_refresh_secret,
    encode_refresh_token,
    hash_password,
    hash_refresh_secret,
    verify_password,
)
from app.db.models import RefreshSession, Role, User
from app.schemas.auth import LoginRequest, RegistrationRequest, SessionResponse, UserResponse

logger = logging.getLogger(__name__)


def _user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        is_active=user.is_active,
        role=user.role.name,
        permissions=sorted(permission.code for permission in user.role.permissions),
        created_at=user.created_at,
    )


async def register_user(
    session: AsyncSession,
    payload: RegistrationRequest,
) -> User:
    duplicate = await session.scalar(select(User.id).where(User.email == payload.email))
    if duplicate:
        raise AppError(
            status_code=409,
            code="email_already_registered",
            title="Email is already registered",
            detail="An account with this email address already exists.",
        )

    role = await session.scalar(select(Role).where(Role.name == RoleName.EMPLOYEE))
    if role is None:
        raise AppError(
            status_code=503,
            code="identity_configuration_missing",
            title="Identity configuration is unavailable",
            detail="The default account role has not been configured.",
        )

    settings = get_settings()
    user = User(
        full_name=payload.full_name,
        email=str(payload.email),
        password_hash=hash_password(payload.password),
        is_active=settings.automatic_account_activation,
        role=role,
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise AppError(
            status_code=409,
            code="email_already_registered",
            title="Email is already registered",
            detail="An account with this email address already exists.",
        ) from error
    await session.refresh(user)
    logger.info(
        "account_registered",
        extra={"user_id": user.id, "automatic_activation": user.is_active},
    )
    return user


async def authenticate_user(session: AsyncSession, payload: LoginRequest) -> User:
    user = await session.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        logger.warning("authentication_failed", extra={"reason": "invalid_credentials"})
        raise AppError(
            status_code=401,
            code="invalid_credentials",
            title="Authentication failed",
            detail="The email or password is incorrect.",
        )
    if not user.is_active:
        logger.warning("authentication_failed", extra={"user_id": user.id, "reason": "inactive"})
        raise AppError(
            status_code=403,
            code="account_inactive",
            title="Account is inactive",
            detail="This account is not active. Contact an administrator.",
        )
    return user


async def create_session(
    session: AsyncSession,
    user: User,
    *,
    user_agent: str | None,
    ip_address: str | None,
    family_id: str | None = None,
) -> tuple[SessionResponse, str]:
    settings = get_settings()
    now = datetime.now(UTC)
    refresh_secret = create_refresh_secret()
    refresh_session = RefreshSession(
        family_id=family_id or str(uuid.uuid4()),
        user=user,
        token_hash=hash_refresh_secret(refresh_secret),
        expires_at=now + timedelta(days=settings.refresh_token_days),
        created_at=now,
        revoked_at=None,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    session.add(refresh_session)
    await session.flush()
    access_token, expires_in = create_access_token(
        user_id=user.id,
        session_id=refresh_session.id,
    )
    await session.commit()
    return (
        SessionResponse(
            access_token=access_token,
            expires_in=expires_in,
            user=_user_response(user),
        ),
        encode_refresh_token(refresh_session.id, refresh_secret),
    )


async def rotate_session(
    session: AsyncSession,
    *,
    session_id: str,
    secret: str,
    user_agent: str | None,
    ip_address: str | None,
) -> tuple[SessionResponse, str]:
    current = await session.get(RefreshSession, session_id)
    if current is None or not hmac.compare_digest(
        current.token_hash,
        hash_refresh_secret(secret),
    ):
        raise _invalid_refresh_error()

    now = datetime.now(UTC)
    if current.revoked_at is not None:
        await session.execute(
            update(RefreshSession)
            .where(RefreshSession.family_id == current.family_id)
            .values(revoked_at=now)
        )
        await session.commit()
        logger.warning(
            "refresh_token_replay_detected",
            extra={"session_id": current.id, "family_id": current.family_id},
        )
        raise _invalid_refresh_error()
    expires_at = current.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= now or not current.user.is_active:
        current.revoked_at = now
        await session.commit()
        raise _invalid_refresh_error()

    current.revoked_at = now
    response, refresh_token = await create_session(
        session,
        current.user,
        user_agent=user_agent,
        ip_address=ip_address,
        family_id=current.family_id,
    )
    logger.info("refresh_token_rotated", extra={"user_id": current.user_id})
    return response, refresh_token


async def revoke_session(
    session: AsyncSession,
    *,
    session_id: str,
    secret: str,
) -> None:
    current = await session.get(RefreshSession, session_id)
    if current is None or not hmac.compare_digest(
        current.token_hash,
        hash_refresh_secret(secret),
    ):
        return
    if current.revoked_at is None:
        current.revoked_at = datetime.now(UTC)
        await session.commit()
        logger.info("session_revoked", extra={"user_id": current.user_id})


def _invalid_refresh_error() -> AppError:
    return AppError(
        status_code=401,
        code="invalid_refresh_token",
        title="Session could not be refreshed",
        detail="The refresh credential is expired, revoked, or invalid.",
    )
