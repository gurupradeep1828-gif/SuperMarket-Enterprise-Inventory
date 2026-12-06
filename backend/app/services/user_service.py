"""User administration and branch assignment service."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.core.security import hash_password
from app.models.user import User
from app.repositories.audit_repo import AuditRepository
from app.repositories.branch_repo import BranchRepository
from app.repositories.user_repo import UserRepository
from app.schemas.user import UserCreate, UserOut, UserUpdate


class UserService:
    """Service layer for user administration and branch assignments."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.branches = BranchRepository(db)
        self.audit = AuditRepository(db)

    @staticmethod
    def to_out(user: User) -> UserOut:
        return UserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            role_name=user.role.name,
            branch_ids=[ba.branch_id for ba in user.branch_assignments],
            is_active=user.is_active,
            must_reset_password=user.must_reset_password,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    def _validate_branches(self, role_name: str, branch_ids: list[uuid.UUID]) -> None:
        if role_name == "BRANCH_MANAGER" and not branch_ids:
            raise BusinessRuleError("BRANCH_MANAGER must be assigned to at least one branch.")
        for bid in branch_ids:
            if self.branches.get_by_id(bid) is None:
                raise NotFoundError(f"Assigned branch '{bid}' does not exist.")

    def list_users(self, *, branch_id: uuid.UUID | None = None) -> list[UserOut]:
        return [self.to_out(u) for u in self.users.list_users(branch_id=branch_id)]

    def create_user(
        self, data: UserCreate, *, actor_id: uuid.UUID, ip_address: str | None, request_id: str | None
    ) -> UserOut:
        email = data.email.lower().strip()
        if self.users.get_by_email(email):
            raise ConflictError(f"User with email '{email}' already exists.")

        role = self.users.get_role_by_name(data.role_name)
        if role is None:
            raise NotFoundError(f"Role '{data.role_name}' is not configured.")

        self._validate_branches(data.role_name, data.branch_ids)

        user = User(
            email=email,
            full_name=data.full_name,
            phone=data.phone,
            password_hash=hash_password(data.password),
            role_id=role.id,
            must_reset_password=data.must_reset_password,
        )
        self.db.add(user)
        self.db.flush()

        if data.branch_ids:
            self.users.replace_branch_assignments(user_id=user.id, branch_ids=data.branch_ids, assigned_by=actor_id)

        self.audit.create(
            user_id=actor_id,
            action="USER_CREATED",
            entity_type="user",
            entity_id=str(user.id),
            new_values={"email": email, "role": data.role_name, "branch_ids": [str(b) for b in data.branch_ids]},
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        refreshed = self.users.get_by_id(user.id)
        assert refreshed is not None
        return self.to_out(refreshed)

    def update_user(
        self,
        user_id: uuid.UUID,
        data: UserUpdate,
        *,
        actor_id: uuid.UUID,
        ip_address: str | None,
        request_id: str | None,
    ) -> UserOut:
        user = self.users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found.")

        old_values = {
            "full_name": user.full_name,
            "is_active": user.is_active,
            "role": user.role.name,
            "branch_ids": [str(ba.branch_id) for ba in user.branch_assignments],
        }

        target_role_name = data.role_name or user.role.name
        if data.role_name:
            role = self.users.get_role_by_name(data.role_name)
            if role is None:
                raise NotFoundError(f"Role '{data.role_name}' not found.")
            user.role_id = role.id

        if data.full_name is not None:
            user.full_name = data.full_name
        if data.phone is not None:
            user.phone = data.phone
        if data.is_active is not None:
            user.is_active = data.is_active
            if not data.is_active:
                self.users.revoke_all_user_sessions(user.id)

        if data.branch_ids is not None:
            self._validate_branches(target_role_name, data.branch_ids)
            self.users.replace_branch_assignments(user_id=user.id, branch_ids=data.branch_ids, assigned_by=actor_id)
        else:
            self._validate_branches(target_role_name, [ba.branch_id for ba in user.branch_assignments])

        self.audit.create(
            user_id=actor_id,
            action="USER_UPDATED",
            entity_type="user",
            entity_id=str(user.id),
            old_values=old_values,
            new_values=data.model_dump(exclude_unset=True, mode="json"),
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        refreshed = self.users.get_by_id(user.id)
        assert refreshed is not None
        return self.to_out(refreshed)
