"""Module mẫu REST + WebSocket, dùng cùng xác thực và hub có giới hạn với workspace."""

from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.modules.auth.dependencies import CurrentUser, TeacherUser, authenticate_websocket
from app.modules.rooms import service
from app.modules.rooms.schemas import RoomCreate, RoomRead
from app.realtime.hub import ConnectionLimitError, hub, origin_allowed

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]
CHANNEL = "rooms"


@router.get("", response_model=list[RoomRead])
def list_rooms(db: DbSession, user: CurrentUser):
    return service.list_rooms(db)


@router.post("", response_model=RoomRead, status_code=status.HTTP_201_CREATED)
def create_room(data: RoomCreate, db: DbSession, user: TeacherUser):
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
    try:
        with SessionLocal() as db:
            user = await authenticate_websocket(websocket, db)
        if user is None:
            return
        hub.subscribe(CHANNEL, websocket)
        while True:
            message = await websocket.receive_json()
            if message.get("type") == "ping":
                await hub.send(websocket, {"type": "pong"})
    except ConnectionLimitError:
        await websocket.close(code=4429, reason="Đã đạt giới hạn kết nối")
    except (WebSocketDisconnect, ValueError, RuntimeError, OSError, TimeoutError):
        pass
    finally:
        hub.unsubscribe(CHANNEL, websocket)
