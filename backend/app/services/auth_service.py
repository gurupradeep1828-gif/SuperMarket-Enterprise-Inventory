"""Authentication, session rotation, lockout, and password management service."""

from datetime import UTC, datetime, timedelta
import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_password_reset_token,
    decode_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    needs_password_rehash,
    verify_password,
)
from app.database.base import utc_now
from app.models.user import User
from app.repositories.audit_repo import AuditRepository
from app.repositories.user_repo import UserRepository
from app.schemas.auth import AuthenticatedUserInfo, TokenResponse


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _extract_permissions(user: User) -> list[str]:
    if not user.role:
        return []
    return sorted({rp.permission.code for rp in user.role.role_permissions if rp.permission})


def _extract_branch_ids(user: User) -> list[uuid.UUID]:
    return [ba.branch_id for ba in user.branch_assignments]


class AuthService:
    """Handles login, token refresh/rotation, logout, password reset, and session revocation."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.audit = AuditRepository(db)
        self.settings = get_settings()

    def _build_token_response(
        self, *, user: User, session_id: uuid.UUID, refresh_token: str
    ) -> TokenResponse:
        permissions = _extract_permissions(user)
        branch_ids = _extract_branch_ids(user)
        access_token = create_access_token(
            subject=str(user.id),
            role=user.role.name,
            branch_ids=[str(b) for b in branch_ids],
            session_id=str(session_id),
        )
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=self.settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=AuthenticatedUserInfo(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                role=user.role.name,
                permissions=permissions,
                branch_ids=branch_ids,
                must_reset_password=user.must_reset_password,
            ),
        )

    def login(
        self,
        *,
        email: str,
        password: str,
        ip_address: str | None,
        user_agent: str | None,
        request_id: str | None = None,
    ) -> TokenResponse:
        normalized_email = email.lower().strip()
        user = self.users.get_by_email(normalized_email)

        if user is None:
            self.users.record_login_attempt(
                user_id=None,
                email_attempted=normalized_email,
                success=False,
                ip_address=ip_address,
                user_agent=user_agent,
                failure_reason="USER_NOT_FOUND",
            )
            self.db.commit()
            raise UnauthorizedError("Invalid email or password.")

        now = utc_now()
        locked_until = _ensure_utc(user.locked_until)
        if locked_until and locked_until > now:
            self.users.record_login_attempt(
                user_id=user.id,
                email_attempted=normalized_email,
                success=False,
                ip_address=ip_address,
                user_agent=user_agent,
                failure_reason="ACCOUNT_LOCKED",
            )
            self.db.commit()
            raise ForbiddenError("Account temporarily locked due to repeated failed login attempts.")

        if not user.is_active:
            self.users.record_login_attempt(
                user_id=user.id,
                email_attempted=normalized_email,
                success=False,
                ip_address=ip_address,
                user_agent=user_agent,
                failure_reason="ACCOUNT_INACTIVE",
            )
            self.db.commit()
            raise ForbiddenError("User account is deactivated.")

        if not verify_password(password, user.password_hash):
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= self.settings.MAX_FAILED_LOGIN_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=self.settings.ACCOUNT_LOCKOUT_MINUTES)
            self.users.record_login_attempt(
                user_id=user.id,
                email_attempted=normalized_email,
                success=False,
                ip_address=ip_address,
                user_agent=user_agent,
                failure_reason="INVALID_PASSWORD",
            )
            self.db.commit()
            raise UnauthorizedError("Invalid email or password.")

        # Success
        user.failed_login_attempts = 0
        user.locked_until = None
        if needs_password_rehash(user.password_hash):
            user.password_hash = hash_password(password)

        raw_refresh = generate_opaque_token()
        session = self.users.create_session(
            user_id=user.id,
            refresh_token_hash=hash_token(raw_refresh),
            expires_at=now + timedelta(days=self.settings.REFRESH_TOKEN_EXPIRE_DAYS),
            device_info=user_agent[:255] if user_agent else None,
            ip_address=ip_address,
        )
        self.users.record_login_attempt(
            user_id=user.id,
            email_attempted=normalized_email,
            success=True,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.audit.create(
            action="USER_LOGIN",
            entity_type="user",
            entity_id=str(user.id),
            user_id=user.id,
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        return self._build_token_response(user=user, session_id=session.id, refresh_token=raw_refresh)

    def refresh_session(
        self,
        *,
        refresh_token: str,
        ip_address: str | None,
        user_agent: str | None,
    ) -> TokenResponse:
        token_digest = hash_token(refresh_token)
        session = self.users.get_session_by_refresh_hash(token_digest)
        if session is None:
            raise UnauthorizedError("Invalid refresh token.")

        now = utc_now()
        if session.revoked_at is not None:
            # Possible refresh token reuse attack: revoke all sessions for this user
            self.users.revoke_all_user_sessions(session.user_id)
            self.db.commit()
            raise UnauthorizedError("Refresh token has been revoked. All sessions terminated for safety.")

        expires_at = _ensure_utc(session.expires_at)
        if expires_at is None or expires_at <= now:
            session.revoked_at = now
            self.db.commit()
            raise UnauthorizedError("Refresh token expired.")

        user = self.users.get_by_id(session.user_id)
        if user is None or not user.is_active:
            session.revoked_at = now
            self.db.commit()
            raise UnauthorizedError("User account is unavailable.")

        # Rotate refresh token
        session.revoked_at = now
        new_raw_refresh = generate_opaque_token()
        new_session = self.users.create_session(
            user_id=user.id,
            refresh_token_hash=hash_token(new_raw_refresh),
            expires_at=now + timedelta(days=self.settings.REFRESH_TOKEN_EXPIRE_DAYS),
            device_info=user_agent[:255] if user_agent else session.device_info,
            ip_address=ip_address or session.ip_address,
        )
        self.db.commit()
        return self._build_token_response(user=user, session_id=new_session.id, refresh_token=new_raw_refresh)

    def logout(
        self,
        *,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        refresh_token: str | None = None,
        revoke_all_sessions: bool = False,
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> None:
        now = utc_now()
        if revoke_all_sessions:
            self.users.revoke_all_user_sessions(user_id)
        else:
            current_sess = self.users.get_session_by_id(session_id)
            if current_sess and current_sess.user_id == user_id and current_sess.revoked_at is None:
                current_sess.revoked_at = now
            if refresh_token:
                rt_sess = self.users.get_session_by_refresh_hash(hash_token(refresh_token))
                if rt_sess and rt_sess.user_id == user_id and rt_sess.revoked_at is None:
                    rt_sess.revoked_at = now
        self.audit.create(
            action="USER_LOGOUT",
            entity_type="user",
            entity_id=str(user_id),
            user_id=user_id,
            new_values={"revoke_all_sessions": revoke_all_sessions},
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()

    def change_password(
        self,
        *,
        user_id: uuid.UUID,
        current_session_id: uuid.UUID,
        current_password: str,
        new_password: str,
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> None:
        user = self.users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        if not verify_password(current_password, user.password_hash):
            raise UnauthorizedError("Current password is incorrect.")

        user.password_hash = hash_password(new_password)
        user.must_reset_password = False
        self.users.revoke_all_user_sessions(user.id, except_session_id=current_session_id)
        self.audit.create(
            action="PASSWORD_CHANGED",
            entity_type="user",
            entity_id=str(user.id),
            user_id=user.id,
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()

    def generate_reset_token_for_user(
        self, *, target_user_id: uuid.UUID, actor_id: uuid.UUID, ip_address: str | None, request_id: str | None
    ) -> str:
        user = self.users.get_by_id(target_user_id)
        if user is None:
            raise NotFoundError("User not found.")
        token = create_password_reset_token(user_id=str(user.id), email=user.email)
        self.audit.create(
            action="PASSWORD_RESET_TOKEN_ISSUED",
            entity_type="user",
            entity_id=str(user.id),
            user_id=actor_id,
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        return token

    def confirm_password_reset(
        self, *, reset_token: str, new_password: str, ip_address: str | None, request_id: str | None
    ) -> None:
        payload = decode_token(reset_token, expected_type="password_reset")
        user_id = uuid.UUID(payload["sub"])
        user = self.users.get_by_id(user_id)
        if user is None or user.email != payload.get("email"):
            raise UnauthorizedError("Invalid password reset token.")
        user.password_hash = hash_password(new_password)
        user.must_reset_password = False
        user.failed_login_attempts = 0
        user.locked_until = None
        self.users.revoke_all_user_sessions(user.id)
        self.audit.create(
            action="PASSWORD_RESET_CONFIRMED",
            entity_type="user",
            entity_id=str(user.id),
            user_id=user.id,
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()

    def revoke_session(
        self,
        *,
        target_session_id: uuid.UUID,
        actor_id: uuid.UUID,
        actor_role: str,
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> None:
        session = self.users.get_session_by_id(target_session_id)
        if session is None:
            raise NotFoundError("Session not found.")
        if actor_role != "SUPER_ADMIN" and session.user_id != actor_id:
            raise ForbiddenError("Cannot revoke another user's session.")
        if session.revoked_at is None:
            session.revoked_at = utc_now()
        self.audit.create(
            action="SESSION_REVOKED",
            entity_type="user_session",
            entity_id=str(session.id),
            user_id=actor_id,
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
