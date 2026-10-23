"""Dependency xác thực & phân quyền cho các module khác.

REST:
    from app.modules.auth.dependencies import CurrentUser, require_roles
    from app.modules.users.models import Role

    @router.get("")                                    # mọi người đã đăng nhập
    def list_rooms(db: DbSession, user: CurrentUser): ...

    @router.post("", dependencies=[Depends(require_roles(Role.LECTURER, Role.ADMIN))])
    def create_room(...): ...

    LecturerUser = Annotated[User, Depends(require_roles(Role.LECTURER, Role.ADMIN))]
    def create_room(data: RoomCreate, db: DbSession, user: LecturerUser): ...  # cần dùng user

WebSocket: xem authenticate_websocket bên dưới.
"""

import asyncio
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


def _unauthorized(detail: str = "Chưa đăng nhập hoặc token không hợp lệ") -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


def user_from_token(db: Session, token: str) -> User | None:
    payload = decode_access_token(token)
    if payload is None:
        return None
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        return None
    user = db.get(User, user_id)
    # Kiểm tra lại CSDL mỗi request -> khoá tài khoản có hiệu lực ngay, không chờ token hết hạn
    return user if user is not None and user.is_active else None


def get_authenticated_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Đã đăng nhập, KỂ CẢ khi chưa đổi mật khẩu tạm / chưa khai báo hồ sơ.
    Chỉ dùng cho các endpoint của auth (me, đổi mật khẩu, khai báo hồ sơ, đăng xuất)."""
    if credentials is None:
        raise _unauthorized()
    user = user_from_token(db, credentials.credentials)
    if user is None:
        raise _unauthorized()
    return user


def get_current_user(user: Annotated[User, Depends(get_authenticated_user)]) -> User:
    """Đã đăng nhập VÀ hoàn tất bước đăng nhập lần đầu. Dùng cho mọi endpoint nghiệp vụ."""
    if user.onboarding_required:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Cần đổi mật khẩu tạm và khai báo hồ sơ trước khi sử dụng hệ thống",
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


AuthenticatedUser = Annotated[User, Depends(get_authenticated_user)]
CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
LecturerUser = Annotated[User, Depends(require_roles(Role.LECTURER, Role.ADMIN))]
StudentUser = Annotated[User, Depends(require_roles(Role.STUDENT))]


async def authenticate_websocket(
    websocket: WebSocket, db: Session, roles: tuple[Role, ...] | None = None
) -> User | None:
    """Gọi SAU websocket.accept(). Client phải gửi {"type": "auth", "token": "<access token>"}
    làm tin nhắn đầu tiên (không đặt token trên URL để tránh lộ trong log).
    Thành công: gửi {"type": "auth_ok"} và trả về User. Thất bại: đóng kết nối, trả về None.

        await websocket.accept()
        user = await authenticate_websocket(websocket, db, roles=(Role.LECTURER, Role.ADMIN))
        if user is None:
            return
    """
    try:
        message = await asyncio.wait_for(websocket.receive_json(), WS_AUTH_TIMEOUT_SECONDS)
    except WebSocketDisconnect:
        return None
    except (TimeoutError, ValueError):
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
    if user.onboarding_required or (roles is not None and user.role not in roles):
        await websocket.close(code=WS_FORBIDDEN, reason="Không có quyền")
        return None
    await websocket.send_json({"type": "auth_ok"})
    return user
