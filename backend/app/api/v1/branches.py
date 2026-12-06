"""Branch management routes with strict per-branch authorization."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_branch_access, require_permission, require_super_admin
from app.database.session import get_db
from app.middleware.request_context import get_client_ip
from app.schemas.branch import BranchCreate, BranchOut, BranchUpdate
from app.services.branch_service import BranchService

router = APIRouter(prefix="/branches", tags=["Branches"])


@router.get("", response_model=list[BranchOut])
def list_branches(
    auth: AuthContext = Depends(require_permission("branch:read")),
    db: Session = Depends(get_db),
) -> list[BranchOut]:
    allowed = None if auth.is_super_admin else list(auth.branch_ids)
    branches = BranchService(db).list_branches(allowed_branch_ids=allowed)
    return [BranchOut.model_validate(b) for b in branches]


@router.post("", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
def create_branch(
    body: BranchCreate,
    request: Request,
    auth: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> BranchOut:
    branch = BranchService(db).create_branch(
        body,
        actor_id=auth.user_id,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return BranchOut.model_validate(branch)


@router.get("/{branch_id}", response_model=BranchOut)
def get_branch(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("branch:read")),
    db: Session = Depends(get_db),
) -> BranchOut:
    branch = enforce_branch_access(auth, branch_id, db)
    return BranchOut.model_validate(branch)


@router.put("/{branch_id}", response_model=BranchOut)
def update_branch(
    branch_id: uuid.UUID,
    body: BranchUpdate,
    request: Request,
    auth: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> BranchOut:
    branch = BranchService(db).update_branch(
        branch_id,
        body,
        actor_id=auth.user_id,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return BranchOut.model_validate(branch)
