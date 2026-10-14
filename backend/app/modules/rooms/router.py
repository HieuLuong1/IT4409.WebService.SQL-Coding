"""Mẫu kết hợp REST + WebSocket: tạo phòng qua REST, client đang mở WebSocket nhận sự kiện ngay.
Module exams dùng đúng cách này cho màn hình giám sát phòng thi.
TODO khi có module auth: yêu cầu đăng nhập/phân quyền cho cả REST và WebSocket."""

from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.rooms import service
from app.modules.rooms.schemas import RoomCreate, RoomRead
from app.realtime.hub import hub, origin_allowed

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]
CHANNEL = "rooms"


@router.get("", response_model=list[RoomRead])
def list_rooms(db: DbSession):
    return service.list_rooms(db)


@router.post("", response_model=RoomRead, status_code=status.HTTP_201_CREATED)
def create_room(data: RoomCreate, db: DbSession):
    room = RoomRead.model_validate(service.create_room(db, data))
    hub.publish_from_thread(CHANNEL, {"type": "room_created", "data": room.model_dump(mode="json")})
    return room


@router.websocket("/ws")
async def rooms_socket(websocket: WebSocket):
    """Nhận {"type": "room_created", "data": RoomRead}; gửi {"type": "ping"} sẽ nhận "pong"."""
    if not origin_allowed(websocket):
        await websocket.close(code=4403)
        return
    await websocket.accept()
    hub.subscribe(CHANNEL, websocket)
    try:
        while True:
            message = await websocket.receive_json()
            if message.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        hub.unsubscribe(CHANNEL, websocket)
