"""Dependency xác thực & phân quyền cho các module khác.

REST:
    from app.modules.auth.dependencies import CurrentUser, TeacherUser, require_roles
    from app.modules.users.models import Role

    @router.get("")                                    # mọi người đã đăng nhập
    def list_rooms(db: DbSession, user: CurrentUser): ...

    @router.post("")                                   # giảng viên + admin
    def create_room(data: RoomCreate, db: DbSession, user: TeacherUser): ...

    @router.delete("/{id}", dependencies=[Depends(require_roles(Role.ADMIN))])
    def delete_room(...): ...

WebSocket: xem authenticate_websocket bên dưới.
"""

import asyncio
import json
from typing import Annotated

from fastapi import Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.modules.users.models import Role, User

_bearer = HTTPBearer(auto_error=False, description="Access token lấy từ /auth/login")

# Mã đóng WebSocket (dải 4000-4999 dành cho ứng dụng)
WS_UNAUTHORIZED = 4401
WS_FORBIDDEN = 4403
WS_AUTH_TIMEOUT_SECONDS = 10


def user_from_token(db: Session, token: str) -> User | None:
    payload = decode_access_token(token)
    if payload is None:
        return None
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return None
    # Đọc lại CSDL mỗi request -> đổi vai trò/xoá tài khoản có hiệu lực ngay
    user = db.get(User, user_id)
    return user if user is not None and user.role is not None else None


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    user = user_from_token(db, credentials.credentials) if credentials else None
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Chưa đăng nhập hoặc phiên đăng nhập đã hết hạn",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_roles(*roles: Role):
    """Tạo dependency chỉ cho phép các vai trò được liệt kê."""
    allowed = frozenset(roles)

    def checker(user: Annotated[User, Depends(get_current_user)]) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, "Bạn không có quyền thực hiện thao tác này"
            )
        return user

    return checker


CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
TeacherUser = Annotated[User, Depends(require_roles(Role.TEACHER, Role.ADMIN))]
StudentUser = Annotated[User, Depends(require_roles(Role.STUDENT))]


async def authenticate_websocket(
    websocket: WebSocket, db: Session, roles: tuple[Role, ...] | None = None
) -> User | None:
    """Gọi SAU websocket.accept(). Client phải gửi {"type": "auth", "token": "<access token>"}
    làm tin nhắn đầu tiên (không đặt token trên URL để tránh lộ trong log).
    Thành công: gửi {"type": "auth_ok"} và trả về User. Thất bại: đóng kết nối, trả về None.

        await websocket.accept()
        user = await authenticate_websocket(websocket, db, roles=(Role.TEACHER, Role.ADMIN))
        if user is None:
            return
    """
    try:
        raw = await asyncio.wait_for(websocket.receive_text(), WS_AUTH_TIMEOUT_SECONDS)
        if len(raw) > 4096:
            await websocket.close(code=1009, reason="Tin nhắn quá lớn")
            return None
        message = json.loads(raw)
    except WebSocketDisconnect:
        return None
    except (TimeoutError, ValueError, KeyError):
        await websocket.close(code=WS_UNAUTHORIZED, reason="Cần gửi token xác thực")
        return None

    token = message.get("token") if isinstance(message, dict) else None
    if not isinstance(message, dict) or message.get("type") != "auth" or not isinstance(token, str):
        await websocket.close(code=WS_UNAUTHORIZED, reason="Tin nhắn đầu tiên phải là auth")
        return None

    user = await run_in_threadpool(user_from_token, db, token)
    if user is None:
        await websocket.close(code=WS_UNAUTHORIZED, reason="Token không hợp lệ")
        return None
    if roles is not None and user.role not in roles:
        await websocket.close(code=WS_FORBIDDEN, reason="Không có quyền")
        return None
    payload = decode_access_token(token)
    if payload is None:
        await websocket.close(code=WS_UNAUTHORIZED, reason="Token hết hạn")
        return None
    websocket.state.auth_expires_at = float(payload["exp"])
    await websocket.send_json({"type": "auth_ok"})
    return user
