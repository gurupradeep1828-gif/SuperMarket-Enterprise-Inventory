"""Inter-branch stock transfer API routes."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.database.session import get_db
from app.schemas.transfer import (
    StockTransferCreate,
    StockTransferOut,
    StockTransferReceiveRequest,
    StockTransferRejectRequest,
)
from app.services.transfer_service import TransferService

router = APIRouter(prefix="/transfers", tags=["Stock Transfers"])


@router.get("", response_model=list[StockTransferOut])
def list_transfers(
    auth: AuthContext = Depends(require_permission("transfer:read")),
    db: Session = Depends(get_db),
) -> list[StockTransferOut]:
    return [StockTransferOut.model_validate(t) for t in TransferService(db).list_transfers(auth)]


@router.post("", response_model=StockTransferOut, status_code=status.HTTP_201_CREATED)
def create_transfer(
    body: StockTransferCreate,
    auth: AuthContext = Depends(require_permission("transfer:request")),
    db: Session = Depends(get_db),
) -> StockTransferOut:
    return StockTransferOut.model_validate(TransferService(db).create_transfer(body, auth=auth))


@router.get("/{transfer_id}", response_model=StockTransferOut)
def get_transfer(
    transfer_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("transfer:read")),
    db: Session = Depends(get_db),
) -> StockTransferOut:
    return StockTransferOut.model_validate(TransferService(db).get_transfer(transfer_id, auth))


@router.post("/{transfer_id}/approve", response_model=StockTransferOut)
def approve_transfer(
    transfer_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("transfer:approve")),
    db: Session = Depends(get_db),
) -> StockTransferOut:
    return StockTransferOut.model_validate(TransferService(db).approve_transfer(transfer_id, auth=auth))


@router.post("/{transfer_id}/reject", response_model=StockTransferOut)
def reject_transfer(
    transfer_id: uuid.UUID,
    body: StockTransferRejectRequest,
    auth: AuthContext = Depends(require_permission("transfer:approve")),
    db: Session = Depends(get_db),
) -> StockTransferOut:
    return StockTransferOut.model_validate(TransferService(db).reject_transfer(transfer_id, body, auth=auth))


@router.post("/{transfer_id}/dispatch", response_model=StockTransferOut)
def dispatch_transfer(
    transfer_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("transfer:dispatch")),
    db: Session = Depends(get_db),
) -> StockTransferOut:
    return StockTransferOut.model_validate(TransferService(db).dispatch_transfer(transfer_id, auth=auth))


@router.post("/{transfer_id}/receive", response_model=StockTransferOut)
def receive_transfer(
    transfer_id: uuid.UUID,
    body: StockTransferReceiveRequest,
    auth: AuthContext = Depends(require_permission("transfer:receive")),
    db: Session = Depends(get_db),
) -> StockTransferOut:
    return StockTransferOut.model_validate(TransferService(db).receive_transfer(transfer_id, body, auth=auth))


@router.post("/{transfer_id}/cancel", response_model=StockTransferOut)
def cancel_transfer(
    transfer_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("transfer:request")),
    db: Session = Depends(get_db),
) -> StockTransferOut:
    return StockTransferOut.model_validate(TransferService(db).cancel_transfer(transfer_id, auth=auth))
