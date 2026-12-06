"""Repository for users, roles, sessions, and login history."""

from datetime import datetime
import uuid

from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session, joinedload

from app.database.base import utc_now
from app.models.rbac import Role, RolePermission, UserBranchAssignment
from app.models.session import LoginHistory, UserSession
from app.models.user import User


class UserRepository:
    """Data access layer for user identity, RBAC, and sessions."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        stmt = (
            select(User)
            .options(
                joinedload(User.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission),
                joinedload(User.branch_assignments),
            )
            .where(User.id == user_id, User.deleted_at.is_(None))
        )
        return self.db.scalar(stmt)

    def get_by_email(self, email: str) -> User | None:
        stmt = (
            select(User)
            .options(
                joinedload(User.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission),
                joinedload(User.branch_assignments),
            )
            .where(User.email == email.lower().strip(), User.deleted_at.is_(None))
        )
        return self.db.scalar(stmt)

    def get_role_by_name(self, name: str) -> Role | None:
        return self.db.scalar(select(Role).where(Role.name == name))

    def list_users(self, *, branch_id: uuid.UUID | None = None) -> list[User]:
        stmt = (
            select(User)
            .options(joinedload(User.role), joinedload(User.branch_assignments))
            .where(User.deleted_at.is_(None))
            .order_by(User.created_at.desc())
        )
        if branch_id is not None:
            stmt = stmt.join(UserBranchAssignment, UserBranchAssignment.user_id == User.id).where(
                UserBranchAssignment.branch_id == branch_id
            )
        return list(self.db.scalars(stmt).unique().all())

    def replace_branch_assignments(
        self, *, user_id: uuid.UUID, branch_ids: list[uuid.UUID], assigned_by: uuid.UUID | None
    ) -> None:
        self.db.execute(delete(UserBranchAssignment).where(UserBranchAssignment.user_id == user_id))
        for idx, bid in enumerate(dict.fromkeys(branch_ids)):
            self.db.add(
                UserBranchAssignment(
                    user_id=user_id,
                    branch_id=bid,
                    is_primary=(idx == 0),
                    assigned_by=assigned_by,
                )
            )
        self.db.flush()

    def create_session(
        self,
        *,
        user_id: uuid.UUID,
        refresh_token_hash: str,
        expires_at: datetime,
        device_info: str | None,
        ip_address: str | None,
    ) -> UserSession:
        session = UserSession(
            user_id=user_id,
            refresh_token_hash=refresh_token_hash,
            expires_at=expires_at,
            device_info=device_info,
            ip_address=ip_address,
        )
        self.db.add(session)
        self.db.flush()
        return session

    def get_session_by_id(self, session_id: uuid.UUID) -> UserSession | None:
        return self.db.get(UserSession, session_id)

    def get_session_by_refresh_hash(self, refresh_token_hash: str) -> UserSession | None:
        return self.db.scalar(select(UserSession).where(UserSession.refresh_token_hash == refresh_token_hash))

    def list_user_sessions(self, user_id: uuid.UUID) -> list[UserSession]:
        return list(
            self.db.scalars(
                select(UserSession).where(UserSession.user_id == user_id).order_by(desc(UserSession.created_at))
            ).all()
        )

    def revoke_all_user_sessions(self, user_id: uuid.UUID, *, except_session_id: uuid.UUID | None = None) -> int:
        now = utc_now()
        stmt = select(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        if except_session_id is not None:
            stmt = stmt.where(UserSession.id != except_session_id)
        sessions = list(self.db.scalars(stmt).all())
        for sess in sessions:
            sess.revoked_at = now
        self.db.flush()
        return len(sessions)

    def record_login_attempt(
        self,
        *,
        user_id: uuid.UUID | None,
        email_attempted: str,
        success: bool,
        ip_address: str | None,
        user_agent: str | None,
        failure_reason: str | None = None,
    ) -> LoginHistory:
        entry = LoginHistory(
            user_id=user_id,
            email_attempted=email_attempted,
            success=success,
            ip_address=ip_address,
            user_agent=user_agent,
            failure_reason=failure_reason,
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def list_login_history(self, *, user_id: uuid.UUID | None = None, limit: int = 100) -> list[LoginHistory]:
        stmt = select(LoginHistory).order_by(desc(LoginHistory.created_at)).limit(limit)
        if user_id is not None:
            stmt = stmt.where(LoginHistory.user_id == user_id)
        return list(self.db.scalars(stmt).all())
