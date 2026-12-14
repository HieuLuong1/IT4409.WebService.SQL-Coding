"""REST ghi dữ liệu; socket đã xác thực chỉ nhận thông báo theo quyền truy cập."""

import asyncio
import json
import logging
import time
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.core.database import SessionLocal
from app.modules.auth.dependencies import TeacherUser, authenticate_websocket
from app.modules.users.models import Role
from app.modules.workspace.services import common as access_service
from app.modules.workspace.services import rooms as room_service
from app.realtime.hub import ConnectionLimitError, hub, origin_allowed

router = APIRouter()
logger = logging.getLogger(__name__)
WORKSPACE_CHANNEL = "workspace:staff"
CATALOG_CHANNEL = "workspace:catalog"


def room_channel(room_id: int) -> str:
    return f"workspace:room:{room_id}:staff"


def student_room_channel(room_id: int, user_id: int | None = None) -> str:
    suffix = f":user:{user_id}" if user_id is not None else ""
    return f"workspace:room:{room_id}:students{suffix}"


def event(event_type: str, room_id: int | None = None, data=None):
    return jsonable_encoder(
        {
            "type": event_type,
            "roomId": str(room_id) if room_id else None,
            "occurredAt": datetime.now(UTC),
            "data": data,
        }
    )


def publish_change(event_type: str, room_id: int, data=None, user_id: int | None = None):
    message = event(event_type, room_id, data)
    targets = [(room_channel(room_id), message), (WORKSPACE_CHANNEL, message)]
    if event_type in {"room_created", "room_updated", "room_deleted"}:
        targets += [
            (CATALOG_CHANNEL, event("catalog_changed")),
            (student_room_channel(room_id), event(event_type, room_id)),
        ]
    if user_id is not None:
        # Chỉ sinh viên sở hữu nhận thông báo bài làm, tránh broadcast N² khi thi đồng thời.
        targets += [
            (student_room_channel(room_id, user_id), event(event_type, room_id)),
            (f"workspace:user:{user_id}", event("catalog_changed")),
        ]
    for channel, payload in targets:
        try:
            hub.publish_from_thread(channel, payload)
        except Exception:
            logger.exception("Không phát được %s tới %s sau commit", event_type, channel)


def load_room(room_id, user, *, member_only=False):
    with SessionLocal() as db:
        access_service.require_room_access(db, room_id, user, member_only=member_only)
        return jsonable_encoder(room_service.get_room(db, room_id, user, study=user.role == Role.STUDENT))


def check_room_access(room_id, user):
    with SessionLocal() as db:
        access_service.require_room_access(db, room_id, user, member_only=True)


async def publish_presence(room_id):
    message = event("presence_changed", room_id, hub.presence(room_id))
    await hub.publish(room_channel(room_id), message)
    await hub.publish(WORKSPACE_CHANNEL, message)


async def send_snapshot(websocket, room_id, user):
    if room_id is None:
        await hub.send(websocket, event("workspace_ready"))
    else:
        room = await run_in_threadpool(load_room, room_id, user, member_only=True)
        await hub.send(websocket, event("room_snapshot", room_id, room))
        if user.role != Role.STUDENT:
            await hub.send(websocket, event("presence_changed", room_id, hub.presence(room_id)))


async def reject(websocket, room_id, message, code):
    try:
        await hub.send(websocket, event("error", room_id, {"message": message}))
        await websocket.close(code=code)
    except (WebSocketDisconnect, OSError, RuntimeError, TimeoutError):
        pass


def subscription_channels(room_id: int | None, user) -> list[str]:
    """Kênh mà kết nối được nghe: sinh viên chỉ nhận thông báo chung và của chính mình."""
    student = user.role == Role.STUDENT
    if room_id is not None:
        if student:
            return [student_room_channel(room_id), student_room_channel(room_id, user.user_id)]
        return [room_channel(room_id)]
    return [CATALOG_CHANNEL, f"workspace:user:{user.user_id}"] if student else [WORKSPACE_CHANNEL]


async def _answer(websocket, room_id, user, message):
    if not isinstance(message, dict):
        await hub.send(websocket, event("error", room_id, {"message": "Cần object JSON."}))
    elif message.get("type") == "ping":
        await hub.send(websocket, event("pong", room_id))
    elif message.get("type") == "sync":
        await send_snapshot(websocket, room_id, user)
    else:
        await hub.send(websocket, event("error", room_id, {"message": "Chỉ hỗ trợ ping và sync."}))


async def _receive_messages(websocket, room_id, user):
    """Nhận ping/sync cho tới khi token hết hạn, client im lặng quá lâu hoặc gửi sai giao thức."""
    while True:
        remaining = websocket.state.auth_expires_at - time.time()
        if remaining <= 0:
            await reject(websocket, room_id, "Phiên đăng nhập đã hết hạn.", 4401)
            return
        try:
            raw = await asyncio.wait_for(websocket.receive_text(), min(60, remaining))
            if len(raw) > 4096:
                await websocket.close(code=1009)
                return
            message = json.loads(raw)
        except TimeoutError:
            code = 4401 if time.time() >= websocket.state.auth_expires_at else 1013
            await reject(websocket, room_id, "Kết nối hết hạn, vui lòng kết nối lại.", code)
            return
        except KeyError:
            await websocket.close(code=1003)
            return
        except (ValueError, TypeError):
            await hub.send(websocket, event("error", room_id, {"message": "JSON không hợp lệ."}))
            continue
        await _answer(websocket, room_id, user, message)


async def serve(websocket: WebSocket, room_id: int | None = None):
    if not origin_allowed(websocket):
        await websocket.close(code=4403)
        return
    if room_id is not None and room_id <= 0:
        await websocket.close(code=4404)
        return
    await websocket.accept()
    channels = []
    user = None
    registered = False
    try:
        # Session đóng ngay sau handshake, không giữ DB connection cho mỗi thí sinh.
        with SessionLocal() as db:
            user = await authenticate_websocket(websocket, db)
        if user is None:
            return
        student = user.role == Role.STUDENT
        if room_id is not None:
            await run_in_threadpool(check_room_access, room_id, user)
        channels = subscription_channels(room_id, user)
        hub.register(websocket, user_id=user.user_id, student=student, room_id=room_id)
        registered = True
        for channel in channels:
            hub.subscribe(channel, websocket)
        await send_snapshot(websocket, room_id, user)
        if student and room_id is not None:
            await publish_presence(room_id)
        await _receive_messages(websocket, room_id, user)
    except ConnectionLimitError as exc:
        await reject(websocket, room_id, str(exc), 4429)
    except HTTPException as exc:
        await reject(websocket, room_id, str(exc.detail), 4404 if exc.status_code == 404 else 4403)
    except SQLAlchemyError:
        logger.exception("Không đọc được dữ liệu phòng %s", room_id)
        await reject(websocket, room_id, "Chưa đọc được dữ liệu phòng.", 1013)
    except (WebSocketDisconnect, OSError, RuntimeError, TimeoutError):
        pass
    finally:
        if registered:
            for channel in channels:
                hub.unsubscribe(channel, websocket)
            if room_id is not None and user and user.role == Role.STUDENT:
                await publish_presence(room_id)


@router.get("/realtime/metrics")
async def metrics(user: TeacherUser):
    return hub.metrics()


@router.websocket("/ws")
async def workspace_socket(websocket: WebSocket):
    await serve(websocket)


@router.websocket("/rooms/{room_id}/ws")
async def room_socket(websocket: WebSocket, room_id: int):
    await serve(websocket, room_id)
