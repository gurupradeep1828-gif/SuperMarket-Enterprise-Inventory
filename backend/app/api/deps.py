"""FastAPI dependencies for authentication, RBAC permissions, and branch isolation."""

from dataclasses import dataclass
from datetime import UTC
import uuid

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import BranchAccessDeniedError, ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import decode_token
from app.database.base import utc_now
from app.database.session import get_db
from app.models.branch import Branch
from app.repositories.branch_repo import BranchRepository
from app.repositories.user_repo import UserRepository

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    """Authenticated request identity resolved fresh from database state."""

    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    permissions: frozenset[str]
    branch_ids: tuple[uuid.UUID, ...]
    session_id: uuid.UUID

    @property
    def is_super_admin(self) -> bool:
        return self.role == "SUPER_ADMIN"


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Validate Bearer JWT, verify active session in DB, and build AuthContext."""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Authentication credentials were not provided.")

    payload = decode_token(credentials.credentials, expected_type="access")
    try:
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError("Malformed authentication token claims.") from exc

    repo = UserRepository(db)
    session = repo.get_session_by_id(session_id)
    now = utc_now()
    if session is None or session.user_id != user_id or session.revoked_at is not None:
        raise UnauthorizedError("Session is invalid or has been revoked.")

    expires_at = session.expires_at if session.expires_at.tzinfo else session.expires_at.replace(tzinfo=UTC)
    if expires_at <= now:
        raise UnauthorizedError("Session has expired.")

    user = repo.get_by_id(user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("User account is inactive or unavailable.")

    permissions = frozenset(
        rp.permission.code for rp in user.role.role_permissions if rp.permission is not None
    )
    branch_ids = tuple(ba.branch_id for ba in user.branch_assignments)

    return AuthContext(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name,
        permissions=permissions,
        branch_ids=branch_ids,
        session_id=session.id,
    )


def require_permission(permission_code: str):
    """Dependency factory enforcing granular permission membership."""

    def _checker(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if permission_code not in auth.permissions:
            raise ForbiddenError(f"Missing required permission: '{permission_code}'.")
        return auth

    return _checker


def require_super_admin(auth: AuthContext = Depends(get_auth_context)) -> AuthContext:
    """Restrict endpoint exclusively to SUPER_ADMIN."""
    if not auth.is_super_admin:
        raise ForbiddenError("Super Admin privileges are required for this action.")
    return auth


def enforce_branch_access(auth: AuthContext, branch_id: uuid.UUID, db: Session) -> Branch:
    """Validate that the authenticated user is authorized for branch_id and that it exists."""
    if not auth.is_super_admin and branch_id not in auth.branch_ids:
        raise BranchAccessDeniedError("Access denied: you are not authorized for the requested branch.")

    branch = BranchRepository(db).get_by_id(branch_id)
    if branch is None:
        raise NotFoundError("Branch not found.")
    return branch
