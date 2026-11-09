"""Thông báo thay đổi của workspace thật; REST vẫn là nơi ghi dữ liệu nghiệp vụ."""

import json
import logging
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.core.database import SessionLocal
from app.modules.auth.dependencies import authenticate_websocket
from app.modules.workspace import service
from app.realtime.hub import hub, origin_allowed

router = APIRouter()
logger = logging.getLogger(__name__)
WORKSPACE_CHANNEL = "workspace"
ChangeType = Literal[
    "room_created", "room_updated", "room_deleted", "attempt_started", "submission_created"
]


def room_channel(room_id: int) -> str:
    return f"workspace:room:{room_id}"


def event(event_type: str, room_id: int | None = None, data=None):
    return jsonable_encoder(
        {
            "type": event_type,
            "roomId": str(room_id) if room_id is not None else None,
            "occurredAt": datetime.now(UTC),
            "data": data,
        }
    )


def publish_change(event_type: ChangeType, room_id: int, data=None) -> None:
    """Chỉ gọi từ REST endpoint sau commit; lỗi mạng không biến bài đã lưu thành lỗi nộp."""
    message = event(event_type, room_id, data)
    for channel in (room_channel(room_id), WORKSPACE_CHANNEL):
        try:
            hub.publish_from_thread(channel, message)
        except Exception:
            logger.exception("Không phát được %s tới %s sau commit", event_type, channel)


def load_room(room_id: int, user):
    # Không giữ session/connection DB suốt vòng đời WebSocket.
    with SessionLocal() as db:
        return jsonable_encoder(service.get_room(db, room_id, user))


async def send_snapshot(websocket: WebSocket, room_id: int | None, user):
    if room_id is None:
        await hub.send(websocket, event("workspace_ready"))
    else:
        room = await run_in_threadpool(load_room, room_id, user)
        await hub.send(websocket, event("room_snapshot", room_id, room))


async def reject(websocket: WebSocket, room_id: int | None, message: str, code: int):
    try:
        await hub.send(websocket, event("error", room_id, {"message": message}))
        await websocket.close(code=code)
    except (WebSocketDisconnect, OSError, RuntimeError, TimeoutError):
        pass


async def serve(websocket: WebSocket, room_id: int | None = None):
    if not origin_allowed(websocket):
        await websocket.close(code=4403)
        return
    if room_id is not None and room_id <= 0:
        await websocket.close(code=4404)
        return
    await websocket.accept()
    with SessionLocal() as auth_db:
        user = await authenticate_websocket(websocket, auth_db)
    if user is None:
        return
    channel = room_channel(room_id) if room_id is not None else WORKSPACE_CHANNEL
    # Đăng ký trước khi đọc snapshot để không bỏ lỡ commit diễn ra trong lúc đọc DB.
    hub.subscribe(channel, websocket)
    try:
        await send_snapshot(websocket, room_id, user)
        while True:
            try:
                raw = await websocket.receive_text()
                if len(raw) > 4096:
                    await websocket.close(code=1009)
                    return
                message = json.loads(raw)
            except KeyError:
                await websocket.close(code=1003)
                return
            except (ValueError, TypeError):
                await hub.send(
                    websocket, event("error", room_id, {"message": "Tin nhắn phải là JSON hợp lệ."})
                )
                continue
            if not isinstance(message, dict):
                await hub.send(
                    websocket, event("error", room_id, {"message": "Tin nhắn phải là object JSON."})
                )
            elif message.get("type") == "ping":
                await hub.send(websocket, event("pong", room_id))
            elif message.get("type") == "sync":
                await send_snapshot(websocket, room_id, user)
            else:
                await hub.send(
                    websocket,
                    event("error", room_id, {"message": "Chỉ hỗ trợ sự kiện ping và sync."}),
                )
    except HTTPException as exc:
        await reject(websocket, room_id, str(exc.detail), 4404 if exc.status_code == 404 else 4403)
    except SQLAlchemyError:
        logger.exception("Không đọc được snapshot của phòng %s", room_id)
        await reject(websocket, room_id, "Chưa đọc được dữ liệu phòng.", 1013)
    except (WebSocketDisconnect, OSError, RuntimeError, TimeoutError):
        pass
    finally:
        hub.unsubscribe(channel, websocket)


@router.websocket("/ws")
async def workspace_socket(websocket: WebSocket):
    """Thông báo thay đổi để danh sách phòng tự tải lại qua REST."""
    await serve(websocket)


@router.websocket("/rooms/{room_id}/ws")
async def room_socket(websocket: WebSocket, room_id: int):
    """Theo dõi một phòng có thật; kết nối/reconnect nhận snapshot từ PostgreSQL."""
    await serve(websocket, room_id)
