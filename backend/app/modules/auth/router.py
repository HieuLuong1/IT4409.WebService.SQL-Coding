"""Đăng nhập. Không có đăng ký công khai — Admin tạo tài khoản ở /users.

Token tự chứa (JWT), không lưu phiên trong CSDL: đăng xuất = client xoá token.
"""

import logging
import math
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.integrations.mailer import CredentialMailer, MailError
from app.modules.auth import service
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LoginResponse,
)
from app.modules.users import service as users_service
from app.modules.users.models import User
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


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(data: ForgotPasswordRequest, db: DbSession):
    """Quên mật khẩu: sinh mật khẩu mới, gửi tới email của tài khoản (gửi lỗi thì giữ mật khẩu
    cũ). Mỗi tài khoản chỉ được yêu cầu 1 lần trong FORGOT_PASSWORD_COOLDOWN_SECONDS."""
    user = service.forgot_password_target(db, data.username)
    wait = service.claim_forgot_slot(user.username)
    if wait:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Vui lòng thử lại sau {math.ceil(wait / 60)} phút.",
            headers={"Retry-After": str(wait)},
        )

    def deliver(target: User, password: str) -> None:
        mail.send(
            to=target.email or "",
            username=target.username,
            full_name=target.full_name,
            password=password,
            reason="forgot",
        )

    try:
        with CredentialMailer() as mail:
            users_service.reset_password(db, user, deliver)
    except MailError:
        service.release_forgot_slot(user.username)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Chưa gửi được email. Vui lòng thử lại sau."
        ) from None
    audit_logger.warning(
        "Password reset requested from login page",
        extra={
            "event": "auth.password_forgot",
            "target_user_id": user.user_id,
            "target_username": user.username,
        },
    )
    return ForgotPasswordResponse(
        detail=f"Đã gửi mật khẩu mới tới {service.mask_email(user.email)}"
    )
