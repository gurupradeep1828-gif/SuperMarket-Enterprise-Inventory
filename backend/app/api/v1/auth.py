"""Authentication, session management, and password reset routes."""

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_permission
from app.core.config import get_settings
from app.core.rate_limit import check_login_rate_limit, rate_limiter
from app.database.session import get_db
from app.middleware.request_context import get_client_ip
from app.repositories.user_repo import UserRepository
from app.schemas.auth import (
    AuthenticatedUserInfo,
    LoginHistoryOut,
    LoginRequest,
    LogoutRequest,
    PasswordChangeRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserSessionOut,
)
from app.schemas.common import MessageResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    settings = get_settings()
    ip = get_client_ip(request)
    check_login_rate_limit(
        db,
        ip_address=ip,
        email=body.email,
        limit=settings.RATE_LIMIT_LOGIN_PER_MINUTE,
        window_seconds=60,
        use_db=settings.SERVERLESS_MODE,
    )
    return AuthService(db).login(
        email=body.email,
        password=body.password,
        ip_address=ip,
        user_agent=request.headers.get("user-agent"),
        request_id=getattr(request.state, "request_id", None),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(body: RefreshTokenRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    return AuthService(db).refresh_session(
        refresh_token=body.refresh_token,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    body: LogoutRequest,
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    AuthService(db).logout(
        user_id=auth.user_id,
        session_id=auth.session_id,
        refresh_token=body.refresh_token,
        revoke_all_sessions=body.revoke_all_sessions,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return MessageResponse(message="Logged out successfully.")


@router.get("/me", response_model=AuthenticatedUserInfo)
def get_me(auth: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> AuthenticatedUserInfo:
    user = UserRepository(db).get_by_id(auth.user_id)
    return AuthenticatedUserInfo(
        id=auth.user_id,
        email=auth.email,
        full_name=auth.full_name,
        role=auth.role,
        permissions=sorted(auth.permissions),
        branch_ids=list(auth.branch_ids),
        must_reset_password=user.must_reset_password if user else False,
    )


@router.post("/password/change", response_model=MessageResponse)
def change_password(
    body: PasswordChangeRequest,
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    AuthService(db).change_password(
        user_id=auth.user_id,
        current_session_id=auth.session_id,
        current_password=body.current_password,
        new_password=body.new_password,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return MessageResponse(message="Password updated successfully.")


@router.post("/password-reset/request", response_model=MessageResponse)
def request_password_reset(body: PasswordResetRequest, request: Request) -> MessageResponse:
    ip = get_client_ip(request)
    rate_limiter.check(f"pwd_reset:{ip}:{body.email.lower()}", limit=5, window_seconds=300)
    # Never disclose account existence; admins issue reset tokens via /users/{id}/reset-token or email provider hook
    return MessageResponse(message="If an active account matches that email, reset instructions have been initiated.")


@router.post("/password-reset/confirm", response_model=MessageResponse)
def confirm_password_reset(
    body: PasswordResetConfirmRequest, request: Request, db: Session = Depends(get_db)
) -> MessageResponse:
    AuthService(db).confirm_password_reset(
        reset_token=body.reset_token,
        new_password=body.new_password,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return MessageResponse(message="Password has been reset and existing sessions revoked.")


@router.get("/sessions", response_model=list[UserSessionOut])
def list_my_sessions(auth: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> list[UserSessionOut]:
    return [UserSessionOut.model_validate(s) for s in UserRepository(db).list_user_sessions(auth.user_id)]


@router.post("/sessions/{session_id}/revoke", response_model=MessageResponse)
def revoke_session(
    session_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    AuthService(db).revoke_session(
        target_session_id=session_id,
        actor_id=auth.user_id,
        actor_role=auth.role,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return MessageResponse(message="Session revoked.")


@router.get("/login-history", response_model=list[LoginHistoryOut])
def get_login_history(
    auth: AuthContext = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
    user_id: uuid.UUID | None = None,
) -> list[LoginHistoryOut]:
    return [LoginHistoryOut.model_validate(item) for item in UserRepository(db).list_login_history(user_id=user_id)]
