"""Repository for branches."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.branch import Branch


class BranchRepository:
    """Data access layer for physical supermarket branches."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, branch_id: uuid.UUID) -> Branch | None:
        return self.db.get(Branch, branch_id)

    def get_by_code(self, code: str) -> Branch | None:
        return self.db.scalar(select(Branch).where(Branch.code == code))

    def list_all(self, *, active_only: bool = False, allowed_branch_ids: list[uuid.UUID] | None = None) -> list[Branch]:
        stmt = select(Branch).order_by(Branch.code.asc())
        if active_only:
            stmt = stmt.where(Branch.is_active.is_(True))
        if allowed_branch_ids is not None:
            stmt = stmt.where(Branch.id.in_(allowed_branch_ids))
        return list(self.db.scalars(stmt).all())

    def create(self, branch: Branch) -> Branch:
        self.db.add(branch)
        self.db.flush()
        return branch
