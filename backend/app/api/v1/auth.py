from fastapi import APIRouter, Request, Response, status

from app.api.dependencies import CurrentUser, DatabaseSession
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import decode_refresh_token
from app.schemas.auth import (
    LoginRequest,
    MessageResponse,
    RegistrationRequest,
    SessionResponse,
    UserResponse,
)
from app.services.auth import (
    _user_response,
    authenticate_user,
    create_session,
    register_user,
    revoke_session,
    rotate_session,
)

router = APIRouter()


def _request_context(request: Request) -> tuple[str | None, str | None]:
    user_agent = request.headers.get("user-agent")
    ip_address = request.client.host if request.client else None
    return user_agent, ip_address


def _set_refresh_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=token,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="lax",
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=get_settings().refresh_cookie_name,
        path="/api/v1/auth",
        httponly=True,
        samesite="lax",
    )


def _require_refresh_token(value: str | None) -> tuple[str, str]:
    decoded = decode_refresh_token(value or "")
    if decoded is None:
        raise AppError(
            status_code=401,
            code="invalid_refresh_token",
            title="Session could not be refreshed",
            detail="The refresh credential is expired, revoked, or invalid.",
        )
    return decoded


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(payload: RegistrationRequest, session: DatabaseSession) -> UserResponse:
    user = await register_user(session, payload)
    return _user_response(user)


@router.post("/login", response_model=SessionResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: DatabaseSession,
) -> SessionResponse:
    user = await authenticate_user(session, payload)
    user_agent, ip_address = _request_context(request)
    session_response, refresh_token = await create_session(
        session,
        user,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    _set_refresh_cookie(response, refresh_token)
    return session_response


@router.post("/refresh", response_model=SessionResponse)
async def refresh(
    request: Request,
    response: Response,
    session: DatabaseSession,
) -> SessionResponse:
    refresh_token = request.cookies.get(get_settings().refresh_cookie_name)
    session_id, secret = _require_refresh_token(refresh_token)
    user_agent, ip_address = _request_context(request)
    session_response, next_refresh_token = await rotate_session(
        session,
        session_id=session_id,
        secret=secret,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    _set_refresh_cookie(response, next_refresh_token)
    return session_response


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    session: DatabaseSession,
) -> MessageResponse:
    refresh_token = request.cookies.get(get_settings().refresh_cookie_name)
    decoded = decode_refresh_token(refresh_token or "")
    if decoded is not None:
        await revoke_session(session, session_id=decoded[0], secret=decoded[1])
    _clear_refresh_cookie(response)
    return MessageResponse(message="Session revoked.")


@router.get("/me", response_model=UserResponse)
async def current_user(user: CurrentUser) -> UserResponse:
    return _user_response(user)
