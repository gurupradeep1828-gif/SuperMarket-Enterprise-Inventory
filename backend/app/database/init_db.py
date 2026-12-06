"""Database RBAC seed and initial bootstrap helpers."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.branch import Branch
from app.models.rbac import Permission, Role, RolePermission, UserBranchAssignment
from app.models.user import User

DEFAULT_PERMISSIONS: dict[str, str] = {
    "branch:read": "View assigned or all branches",
    "branch:write": "Create or update branches",
    "user:read": "View user accounts",
    "user:write": "Create, update, or deactivate user accounts",
    "product:read": "View branch products and equivalences",
    "product:write": "Create or update branch products and equivalences",
    "price:read": "View branch prices and price history",
    "price:write": "Update branch product pricing",
    "inventory:read": "View branch inventory, batches, and movements",
    "inventory:adjust": "Perform authorized stock adjustments and damage/expiry writes",
    "inventory:reconcile": "Run and approve inventory reconciliations",
    "supplier:read": "View branch suppliers",
    "supplier:write": "Create or update branch suppliers",
    "purchase:read": "View purchase orders and goods receipts",
    "purchase:write": "Create purchase orders and receive goods",
    "purchase:approve": "Approve purchase orders",
    "transfer:read": "View inter-branch stock transfers",
    "transfer:request": "Request inter-branch stock transfers",
    "transfer:approve": "Approve or reject inter-branch stock transfers",
    "transfer:dispatch": "Dispatch approved stock transfers",
    "transfer:receive": "Receive dispatched stock transfers",
    "billing:read": "View billing integrations, events, and sales transactions",
    "billing:configure": "Configure billing software integrations and mappings",
    "report:read": "View operational and analytics reports",
    "audit:read": "View audit logs and login history",
    "settings:write": "Manage system-wide settings",
}

ROLE_PERMISSIONS_MAP: dict[str, list[str]] = {
    "SUPER_ADMIN": list(DEFAULT_PERMISSIONS.keys()),
    "BRANCH_MANAGER": [
        "branch:read",
        "product:read",
        "product:write",
        "price:read",
        "price:write",
        "inventory:read",
        "inventory:adjust",
        "inventory:reconcile",
        "supplier:read",
        "supplier:write",
        "purchase:read",
        "purchase:write",
        "purchase:approve",
        "transfer:read",
        "transfer:request",
        "transfer:approve",
        "transfer:dispatch",
        "transfer:receive",
        "billing:read",
        "billing:configure",
        "report:read",
    ],
}


def seed_rbac(db: Session) -> dict[str, Role]:
    """Idempotently seed system roles and granular permissions."""
    perms_by_code: dict[str, Permission] = {
        p.code: p for p in db.scalars(select(Permission)).all()
    }
    for code, desc in DEFAULT_PERMISSIONS.items():
        if code not in perms_by_code:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            db.flush()
            perms_by_code[code] = perm

    roles_by_name: dict[str, Role] = {r.name: r for r in db.scalars(select(Role)).all()}
    for role_name, perm_codes in ROLE_PERMISSIONS_MAP.items():
        role = roles_by_name.get(role_name)
        if role is None:
            role = Role(name=role_name, description=f"System role {role_name}")
            db.add(role)
            db.flush()
            roles_by_name[role_name] = role

        existing_perm_ids = {
            rp.permission_id
            for rp in db.scalars(select(RolePermission).where(RolePermission.role_id == role.id)).all()
        }
        for code in perm_codes:
            perm = perms_by_code[code]
            if perm.id not in existing_perm_ids:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    db.commit()
    return roles_by_name


def seed_demo_branches_and_admin(
    db: Session,
    *,
    admin_email: str = "admin@freshmart.com",
    admin_password: str = "Admin@123456!",
) -> tuple[list[Branch], User]:
    """Idempotently seed 4 physical branches and a Super Admin for local development."""
    roles = seed_rbac(db)

    default_branches = [
        ("BR01", "Downtown Central Mart", "Mumbai", "Maharashtra"),
        ("BR02", "Westside Express", "Pune", "Maharashtra"),
        ("BR03", "Northgate Plaza", "Bengaluru", "Karnataka"),
        ("BR04", "Harborview Market", "Chennai", "Tamil Nadu"),
    ]
    branches: list[Branch] = []
    for code, name, city, state in default_branches:
        branch = db.scalar(select(Branch).where(Branch.code == code))
        if branch is None:
            branch = Branch(code=code, name=name, city=city, state=state, timezone="Asia/Kolkata", currency_code="INR")
            db.add(branch)
            db.flush()
        branches.append(branch)

    admin = db.scalar(select(User).where(User.email == admin_email.lower()))
    if admin is None:
        admin = User(
            email=admin_email.lower(),
            full_name="Enterprise Super Admin",
            password_hash=hash_password(admin_password),
            role_id=roles["SUPER_ADMIN"].id,
            is_active=True,
        )
        db.add(admin)
        db.flush()

    # Ensure manager accounts for the 4 branches are only created via explicit scripts if desired
    db.commit()
    return branches, admin


def assign_manager_to_branch(db: Session, *, user: User, branch: Branch) -> None:
    """Helper to assign a branch manager to a branch."""
    existing = db.scalar(
        select(UserBranchAssignment).where(
            UserBranchAssignment.user_id == user.id,
            UserBranchAssignment.branch_id == branch.id,
        )
    )
    if existing is None:
        db.add(UserBranchAssignment(user_id=user.id, branch_id=branch.id, is_primary=True))
        db.flush()
