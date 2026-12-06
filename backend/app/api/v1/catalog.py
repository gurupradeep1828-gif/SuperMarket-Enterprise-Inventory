"""Branch-scoped product catalog, identifier, and equivalence API routes."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_branch_access, require_permission
from app.database.session import get_db
from app.middleware.request_context import get_client_ip
from app.schemas.catalog import (
    BranchProductCreate,
    BranchProductOut,
    BranchProductUpdate,
    CategoryCreate,
    CategoryOut,
    ProductEquivalenceCreate,
    ProductEquivalenceOut,
    ProductIdentifierCreate,
    ProductIdentifierOut,
)
from app.schemas.common import PaginatedResponse
from app.services.catalog_service import CatalogService

router = APIRouter(tags=["Catalog & Equivalences"])


@router.get("/branches/{branch_id}/categories", response_model=list[CategoryOut])
def list_categories(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("product:read")),
    db: Session = Depends(get_db),
) -> list[CategoryOut]:
    enforce_branch_access(auth, branch_id, db)
    return [CategoryOut.model_validate(c) for c in CatalogService(db).list_categories(branch_id)]


@router.post("/branches/{branch_id}/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    branch_id: uuid.UUID,
    body: CategoryCreate,
    auth: AuthContext = Depends(require_permission("product:write")),
    db: Session = Depends(get_db),
) -> CategoryOut:
    enforce_branch_access(auth, branch_id, db)
    cat = CatalogService(db).create_category(branch_id, body, actor_id=auth.user_id)
    return CategoryOut.model_validate(cat)


@router.get("/branches/{branch_id}/products", response_model=PaginatedResponse[BranchProductOut])
def list_products(
    branch_id: uuid.UUID,
    search: str | None = None,
    category_id: uuid.UUID | None = None,
    is_active: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(require_permission("product:read")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[BranchProductOut]:
    enforce_branch_access(auth, branch_id, db)
    items, total = CatalogService(db).list_products(
        branch_id, search=search, category_id=category_id, is_active=is_active, page=page, page_size=page_size
    )
    return PaginatedResponse(
        items=[BranchProductOut.model_validate(p) for p in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/branches/{branch_id}/products",
    response_model=BranchProductOut,
    status_code=status.HTTP_201_CREATED,
)
def create_product(
    branch_id: uuid.UUID,
    body: BranchProductCreate,
    request: Request,
    auth: AuthContext = Depends(require_permission("product:write")),
    db: Session = Depends(get_db),
) -> BranchProductOut:
    enforce_branch_access(auth, branch_id, db)
    prod = CatalogService(db).create_product(
        branch_id,
        body,
        actor_id=auth.user_id,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return BranchProductOut.model_validate(prod)


@router.get("/branches/{branch_id}/products/{product_id}", response_model=BranchProductOut)
def get_product(
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("product:read")),
    db: Session = Depends(get_db),
) -> BranchProductOut:
    enforce_branch_access(auth, branch_id, db)
    prod = CatalogService(db).get_product(branch_id, product_id)
    return BranchProductOut.model_validate(prod)


@router.put("/branches/{branch_id}/products/{product_id}", response_model=BranchProductOut)
def update_product(
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    body: BranchProductUpdate,
    request: Request,
    auth: AuthContext = Depends(require_permission("product:write")),
    db: Session = Depends(get_db),
) -> BranchProductOut:
    enforce_branch_access(auth, branch_id, db)
    prod = CatalogService(db).update_product(
        branch_id,
        product_id,
        body,
        actor_id=auth.user_id,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return BranchProductOut.model_validate(prod)


@router.delete("/branches/{branch_id}/products/{product_id}", response_model=BranchProductOut)
def archive_product(
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("product:write")),
    db: Session = Depends(get_db),
) -> BranchProductOut:
    enforce_branch_access(auth, branch_id, db)
    prod = CatalogService(db).archive_product(
        branch_id,
        product_id,
        actor_id=auth.user_id,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return BranchProductOut.model_validate(prod)


@router.post(
    "/branches/{branch_id}/products/{product_id}/identifiers",
    response_model=ProductIdentifierOut,
    status_code=status.HTTP_201_CREATED,
)
def add_product_identifier(
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    body: ProductIdentifierCreate,
    auth: AuthContext = Depends(require_permission("product:write")),
    db: Session = Depends(get_db),
) -> ProductIdentifierOut:
    enforce_branch_access(auth, branch_id, db)
    ident = CatalogService(db).add_identifier(branch_id, product_id, body)
    return ProductIdentifierOut.model_validate(ident)


@router.get("/product-equivalences", response_model=list[ProductEquivalenceOut])
def list_equivalences(
    auth: AuthContext = Depends(require_permission("product:read")),
    db: Session = Depends(get_db),
) -> list[ProductEquivalenceOut]:
    allowed = None if auth.is_super_admin else auth.branch_ids
    return [ProductEquivalenceOut.model_validate(eq) for eq in CatalogService(db).list_equivalences(allowed_branch_ids=allowed)]


@router.post(
    "/product-equivalences",
    response_model=ProductEquivalenceOut,
    status_code=status.HTTP_201_CREATED,
)
def create_equivalence(
    body: ProductEquivalenceCreate,
    auth: AuthContext = Depends(require_permission("product:write")),
    db: Session = Depends(get_db),
) -> ProductEquivalenceOut:
    eq = CatalogService(db).create_equivalence(
        body,
        actor_id=auth.user_id,
        actor_is_super_admin=auth.is_super_admin,
        actor_branch_ids=auth.branch_ids,
    )
    return ProductEquivalenceOut.model_validate(eq)
