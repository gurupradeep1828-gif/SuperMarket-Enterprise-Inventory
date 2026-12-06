"""Super Admin user administration routes."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_super_admin
from app.database.session import get_db
from app.middleware.request_context import get_client_ip
from app.schemas.user import UserCreate, UserOut, UserUpdate
from app.services.auth_service import AuthService
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", response_model=list[UserOut])
def list_users(
    branch_id: uuid.UUID | None = None,
    _auth: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    return UserService(db).list_users(branch_id=branch_id)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreate,
    request: Request,
    auth: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> UserOut:
    return UserService(db).create_user(
        body,
        actor_id=auth.user_id,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )


@router.put("/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    request: Request,
    auth: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> UserOut:
    return UserService(db).update_user(
        user_id,
        body,
        actor_id=auth.user_id,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )


@router.post("/{user_id}/reset-token")
def issue_password_reset_token(
    user_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    token = AuthService(db).generate_reset_token_for_user(
        target_user_id=user_id,
        actor_id=auth.user_id,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return {"reset_token": token}
