import math
import time
from datetime import timedelta
from threading import Lock

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.modules.auth.schemas import ChangePasswordRequest, LoginRequest, LoginResponse
from app.modules.users import service as users_service
from app.modules.users.models import User
from app.modules.users.schemas import UserRead

LOGIN_FAILED = "Thông tin đăng nhập hoặc mật khẩu chưa chính xác"


def authenticate(db: Session, data: LoginRequest) -> User:
    user = users_service.get_by_username(db, data.username)
    ok, new_hash = verify_password(data.password, user.password_hash if user else None)
    # Cùng một thông báo cho sai tài khoản / sai mật khẩu / chọn sai vai trò để không lộ
    # tài khoản nào tồn tại và thuộc vai trò gì
    if user is None or not ok or user.role is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, LOGIN_FAILED, headers={"WWW-Authenticate": "Bearer"}
        )
    if data.role is not None and user.role != data.role:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, LOGIN_FAILED, headers={"WWW-Authenticate": "Bearer"}
        )
    if new_hash:  # hash cũ (vd. bcrypt) -> lưu lại bằng Argon2
        user.password_hash = new_hash
        db.commit()
    return user


def login(db: Session, data: LoginRequest) -> LoginResponse:
    user = authenticate(db, data)
    expires_in = (
        timedelta(days=settings.remember_me_expire_days)
        if data.remember
        else timedelta(minutes=settings.access_token_expire_minutes)
    )
    return LoginResponse(
        access_token=create_access_token(user.user_id, expires_in, {"role": user.role.value}),
        expires_in=int(expires_in.total_seconds()),
        user=UserRead.model_validate(user),
    )


# ---------------------------------------------------------------- Quên mật khẩu (trang đăng nhập)

# Giới hạn theo tài khoản: chống người khác liên tục đổi mật khẩu của một tài khoản.
# Lưu trong bộ nhớ tiến trình (khởi động lại server thì xoá).
_forgot_requests: dict[str, float] = {}
_forgot_lock = Lock()


def _forgot_key(username: str) -> str:
    return username.strip().lower()


def claim_forgot_slot(username: str) -> int:
    """Ghi nhận một yêu cầu; trả 0 nếu được phép, ngược lại số giây còn phải chờ."""
    key = _forgot_key(username)
    cooldown = settings.forgot_password_cooldown_seconds
    now = time.monotonic()
    with _forgot_lock:
        last = _forgot_requests.get(key)
        if last is not None and now - last < cooldown:
            return max(1, math.ceil(cooldown - (now - last)))
        if len(_forgot_requests) > 10_000:  # dọn mục đã hết hạn để bộ nhớ không phình
            for stale in [k for k, t in _forgot_requests.items() if now - t >= cooldown]:
                del _forgot_requests[stale]
        _forgot_requests[key] = now
    return 0


def release_forgot_slot(username: str) -> None:
    """Gửi email lỗi -> cho phép thử lại ngay."""
    with _forgot_lock:
        _forgot_requests.pop(_forgot_key(username), None)


def reset_forgot_cooldowns() -> None:
    with _forgot_lock:
        _forgot_requests.clear()


def forgot_password_target(db: Session, username: str) -> User:
    """Tài khoản được cấp lại mật khẩu; không có / chưa có email -> lỗi hiển thị cho người dùng."""
    user = users_service.get_by_username(db, username)
    if user is None or user.role is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tên đăng nhập không tồn tại")
    if not user.email:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Tài khoản chưa có email. Liên hệ Quản trị viên."
        )
    return user


def mask_email(email: str | None) -> str:
    """ngan.dk@gmail.com -> ng***@gmail.com"""
    name, _, domain = (email or "").partition("@")
    return f"{name[:2]}***@{domain}"


def change_password(db: Session, user: User, data: ChangePasswordRequest) -> None:
    ok, _ = verify_password(data.current_password, user.password_hash)
    if not ok:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mật khẩu hiện tại không đúng")
    if data.new_password == data.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mật khẩu mới phải khác mật khẩu cũ")
    users_service.set_password(db, user, data.new_password)
