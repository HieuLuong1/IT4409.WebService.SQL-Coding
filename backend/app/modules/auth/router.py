"""Đăng nhập / phiên làm việc. Không có đăng ký công khai — Admin tạo tài khoản ở /users.

Luồng lần đầu đăng nhập (tài khoản Admin vừa cấp):
  POST /login -> user.onboarding_required = true
  -> POST /change-password (đổi mật khẩu tạm, nhận cặp token mới)
  -> POST /complete-profile (GV/SV khai báo họ tên, CCCD, ...)
  -> các API nghiệp vụ khác mới dùng được (trước đó trả 403).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth import service
from app.modules.auth.dependencies import AuthenticatedUser
from app.modules.auth.schemas import (
    ChangePasswordRequest,
    CompleteProfileRequest,
    LoginRequest,
    LoginResponse,
    RefreshRequest,
    TokenPair,
)
from app.modules.users.schemas import UserRead

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]


@router.post("/login", response_model=LoginResponse)
def login(data: LoginRequest, db: DbSession):
    user, tokens = service.login(db, data)
    return LoginResponse(**tokens.model_dump(), user=UserRead.model_validate(user))


@router.post("/refresh", response_model=TokenPair)
def refresh(data: RefreshRequest, db: DbSession):
    return service.refresh(db, data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(data: RefreshRequest, db: DbSession):
    service.logout(db, data.refresh_token)


@router.get("/me", response_model=UserRead)
def me(user: AuthenticatedUser):
    return user


@router.post("/change-password", response_model=TokenPair)
def change_password(data: ChangePasswordRequest, db: DbSession, user: AuthenticatedUser):
    return service.change_password(db, user, data)


@router.post("/complete-profile", response_model=UserRead)
def complete_profile(data: CompleteProfileRequest, db: DbSession, user: AuthenticatedUser):
    return service.complete_profile(db, user, data)
