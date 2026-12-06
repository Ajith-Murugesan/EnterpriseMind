from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.core.security import decode_access_token
from app.db.models import RefreshSession, User
from app.db.session import get_session

bearer = HTTPBearer(auto_error=False)
type DatabaseSession = Annotated[AsyncSession, Depends(get_session)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: DatabaseSession,
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _authentication_error()
    try:
        claims = decode_access_token(credentials.credentials)
        if claims.get("type") != "access":
            raise _authentication_error()
        user_id = str(claims["sub"])
        session_id = str(claims["sid"])
    except (jwt.PyJWTError, KeyError) as error:
        raise _authentication_error() from error

    refresh_session = await session.get(RefreshSession, session_id)
    user = await session.get(User, user_id)
    if refresh_session is None or refresh_session.revoked_at is not None:
        raise _authentication_error()
    expires_at = refresh_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC) or user is None or not user.is_active:
        raise _authentication_error()
    return user


type CurrentUser = Annotated[User, Depends(get_current_user)]


def require_permission(permission: PermissionCode) -> Callable[..., User]:
    async def permission_dependency(user: CurrentUser) -> User:
        effective = {item.code for item in user.role.permissions}
        if permission not in effective:
            raise AppError(
                status_code=403,
                code="permission_denied",
                title="Permission denied",
                detail="Your account does not have permission to perform this action.",
            )
        return user

    return permission_dependency


def _authentication_error() -> AppError:
    return AppError(
        status_code=401,
        code="authentication_required",
        title="Authentication required",
        detail="Provide a valid access token to continue.",
    )
