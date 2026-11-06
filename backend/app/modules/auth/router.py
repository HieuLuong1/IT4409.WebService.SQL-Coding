"""Đăng nhập. Không có đăng ký công khai — Admin tạo tài khoản ở /users.

Token tự chứa (JWT), không lưu phiên trong CSDL: đăng xuất = client xoá token.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth import service
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.schemas import ChangePasswordRequest, LoginRequest, LoginResponse
from app.modules.users.schemas import UserRead

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]


@router.post("/login", response_model=LoginResponse)
def login(data: LoginRequest, db: DbSession):
    return service.login(db, data)


@router.get("/me", response_model=UserRead)
def me(user: CurrentUser):
    return UserRead.model_validate(user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(data: ChangePasswordRequest, db: DbSession, user: CurrentUser):
    service.change_password(db, user, data)
