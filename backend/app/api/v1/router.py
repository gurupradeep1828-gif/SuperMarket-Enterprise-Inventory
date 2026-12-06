"""Version 1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1 import (
    audit,
    auth,
    batches,
    billing,
    branches,
    catalog,
    inventory,
    notifications,
    pricing,
    purchasing,
    reports,
    transfers,
    users,
)

api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(branches.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(audit.router)
api_v1_router.include_router(catalog.router)
api_v1_router.include_router(pricing.router)
api_v1_router.include_router(inventory.router)
api_v1_router.include_router(purchasing.router)
api_v1_router.include_router(billing.router)
api_v1_router.include_router(transfers.router)
api_v1_router.include_router(batches.router)
api_v1_router.include_router(reports.router)
api_v1_router.include_router(notifications.router)
