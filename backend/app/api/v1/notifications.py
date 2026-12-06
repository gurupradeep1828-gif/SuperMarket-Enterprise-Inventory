"""Database-backed notifications (with serverless polling support) and local WebSocket alerts."""

import uuid

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.config import get_settings
from app.core.security import decode_token
from app.database.base import utc_now
from app.database.session import get_db
from app.models.notification import Notification
from app.schemas.common import MessageResponse
from app.schemas.reports import NotificationOut

router = APIRouter(tags=["Notifications & Realtime"])


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    unread_only: bool = False,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[NotificationOut]:
    stmt = select(Notification).order_by(desc(Notification.created_at)).limit(100)
    if not auth.is_super_admin:
        stmt = stmt.where(
            or_(Notification.branch_id.in_(auth.branch_ids), Notification.user_id == auth.user_id)
        )
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    return [NotificationOut.model_validate(n) for n in db.scalars(stmt).all()]


@router.post("/notifications/{notification_id}/read", response_model=MessageResponse)
def mark_notification_read(
    notification_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    notif = db.get(Notification, notification_id)
    if notif is not None and (
        auth.is_super_admin or notif.user_id == auth.user_id or notif.branch_id in auth.branch_ids
    ):
        notif.is_read = True
        notif.read_at = utc_now()
        db.commit()
    return MessageResponse(message="Notification marked as read.")


@router.post("/notifications/read-all", response_model=MessageResponse)
def mark_all_notifications_read(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    stmt = select(Notification).where(Notification.is_read.is_(False))
    if not auth.is_super_admin:
        stmt = stmt.where(
            or_(Notification.branch_id.in_(auth.branch_ids), Notification.user_id == auth.user_id)
        )
    now = utc_now()
    for notif in db.scalars(stmt).all():
        notif.is_read = True
        notif.read_at = now
    db.commit()
    return MessageResponse(message="All notifications marked as read.")


@router.websocket("/ws/alerts")
async def alerts_websocket(websocket: WebSocket, token: str | None = None) -> None:
    """WebSocket channel for persistent ASGI servers; serverless deployments poll /notifications instead."""
    settings = get_settings()
    if settings.SERVERLESS_MODE:
        await websocket.close(code=4426, reason="WebSockets disabled in serverless mode; poll /api/v1/notifications.")
        return

    if not token:
        await websocket.close(code=4401)
        return
    try:
        payload = decode_token(token, expected_type="access")
    except Exception:
        await websocket.close(code=4401)
        return

    await websocket.accept()
    await websocket.send_json({"type": "connected", "user_id": payload["sub"], "role": payload.get("role")})
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
