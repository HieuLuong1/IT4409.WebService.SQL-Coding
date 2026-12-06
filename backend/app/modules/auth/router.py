"""Đăng nhập. Không có đăng ký công khai — Admin tạo tài khoản ở /users.

Token tự chứa (JWT), không lưu phiên trong CSDL: đăng xuất = client xoá token.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth import service
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.schemas import ChangePasswordRequest, LoginRequest, LoginResponse
from app.modules.users.schemas import UserRead

router = APIRouter()
audit_logger = logging.getLogger("queryx.audit")
DbSession = Annotated[Session, Depends(get_db)]


@router.post("/login", response_model=LoginResponse)
def login(data: LoginRequest, db: DbSession):
    try:
        result = service.login(db, data)
    except HTTPException:
        audit_logger.warning(
            "Authentication attempt failed",
            extra={"event": "auth.login_failed", "role": data.role.value if data.role else None},
        )
        raise
    audit_logger.info(
        "User authenticated",
        extra={
            "event": "auth.login_succeeded",
            "actor_id": result.user.id,
            "actor_username": result.user.username,
            "role": result.user.role.value if result.user.role else None,
        },
    )
    return result


@router.get("/me", response_model=UserRead)
def me(user: CurrentUser):
    return UserRead.model_validate(user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(data: ChangePasswordRequest, db: DbSession, user: CurrentUser):
    service.change_password(db, user, data)
    audit_logger.info(
        "User changed password",
        extra={
            "event": "auth.password_changed",
            "actor_id": user.user_id,
            "actor_username": user.username,
            "role": user.role.value if user.role else None,
        },
    )
