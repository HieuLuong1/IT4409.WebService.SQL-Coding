from datetime import timedelta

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


def change_password(db: Session, user: User, data: ChangePasswordRequest) -> None:
    ok, _ = verify_password(data.current_password, user.password_hash)
    if not ok:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mật khẩu hiện tại không đúng")
    if data.new_password == data.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mật khẩu mới phải khác mật khẩu cũ")
    users_service.set_password(db, user, data.new_password)
