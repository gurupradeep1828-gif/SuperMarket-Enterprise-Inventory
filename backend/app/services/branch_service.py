"""Branch management service with audit logging."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.branch import Branch
from app.repositories.audit_repo import AuditRepository
from app.repositories.branch_repo import BranchRepository
from app.schemas.branch import BranchCreate, BranchUpdate


class BranchService:
    """Service layer for supermarket branches."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.branches = BranchRepository(db)
        self.audit = AuditRepository(db)

    def list_branches(self, *, allowed_branch_ids: list[uuid.UUID] | None) -> list[Branch]:
        return self.branches.list_all(allowed_branch_ids=allowed_branch_ids)

    def get_branch(self, branch_id: uuid.UUID) -> Branch:
        branch = self.branches.get_by_id(branch_id)
        if branch is None:
            raise NotFoundError("Branch not found.")
        return branch

    def create_branch(
        self, data: BranchCreate, *, actor_id: uuid.UUID, ip_address: str | None, request_id: str | None
    ) -> Branch:
        if self.branches.get_by_code(data.code.upper()):
            raise ConflictError(f"Branch code '{data.code.upper()}' already exists.")

        branch = Branch(
            code=data.code.upper(),
            name=data.name,
            address=data.address,
            city=data.city,
            state=data.state,
            phone=data.phone,
            email=str(data.email) if data.email else None,
            gstin=data.gstin,
            timezone=data.timezone,
            currency_code=data.currency_code.upper(),
            allow_negative_stock=data.allow_negative_stock,
        )
        self.branches.create(branch)
        self.audit.create(
            branch_id=branch.id,
            user_id=actor_id,
            action="BRANCH_CREATED",
            entity_type="branch",
            entity_id=str(branch.id),
            new_values={"code": branch.code, "name": branch.name},
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        self.db.refresh(branch)
        return branch

    def update_branch(
        self,
        branch_id: uuid.UUID,
        data: BranchUpdate,
        *,
        actor_id: uuid.UUID,
        ip_address: str | None,
        request_id: str | None,
    ) -> Branch:
        branch = self.get_branch(branch_id)
        changes = data.model_dump(exclude_unset=True)
        old_values = {k: getattr(branch, k) for k in changes}
        for key, value in changes.items():
            if key == "currency_code" and value is not None:
                value = value.upper()
            if key == "email" and value is not None:
                value = str(value)
            setattr(branch, key, value)

        self.audit.create(
            branch_id=branch.id,
            user_id=actor_id,
            action="BRANCH_UPDATED",
            entity_type="branch",
            entity_id=str(branch.id),
            old_values=old_values,
            new_values=changes,
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        self.db.refresh(branch)
        return branch
