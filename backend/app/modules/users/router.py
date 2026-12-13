"""Quản lý tài khoản — chỉ Admin. Đây là nơi "đăng ký" tài khoản cho giảng viên/sinh viên.
Không có API xoá: xoá users sẽ CASCADE xoá cả lượt làm bài và bài nộp của người đó."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.integrations.mailer import CredentialMailer, MailError, MailNotConfigured, Reason
from app.modules.auth.dependencies import AdminUser
from app.modules.users import service
from app.modules.users.models import Role, User
from app.modules.users.schemas import (
    AccountCreate,
    BulkCreateRequest,
    BulkCreateResult,
    UserPage,
    UserRead,
    UserStats,
    UserUpdate,
)

router = APIRouter()
audit_logger = logging.getLogger("queryx.audit")
DbSession = Annotated[Session, Depends(get_db)]


@contextmanager
def _mail_errors(action: str) -> Iterator[None]:
    """MailError -> 503 (chưa cấu hình) / 502 (gửi lỗi) với câu báo cho Admin."""
    try:
        yield
    except MailError as exc:
        code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if isinstance(exc, MailNotConfigured)
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(code, f"{exc}. {action}") from None


def _deliverer(mail: CredentialMailer, reason: Reason) -> service.Deliver:
    """Gửi mật khẩu bản rõ (vừa sinh, trước khi hash) vào email riêng của tài khoản."""

    def deliver(user: User, password: str) -> None:
        mail.send(
            to=user.email or "",
            username=user.username,
            full_name=user.full_name,
            password=password,
            reason=reason,
        )

    return deliver


@router.get("", response_model=UserPage)
def list_users(
    db: DbSession,
    _: AdminUser,
    role: Role | None = None,
    q: Annotated[
        str | None, Query(max_length=100, description="Tìm theo tên đăng nhập / họ tên / email")
    ] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    items, total = service.list_users(db, role=role, q=q, offset=offset, limit=limit)
    return UserPage(items=[UserRead.model_validate(u) for u in items], total=total)


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(data: AccountCreate, db: DbSession, admin: AdminUser):
    """Tạo tài khoản; mật khẩu do hệ thống sinh và gửi thẳng tới email người dùng (Admin không
    nhìn thấy). Gửi email lỗi thì tài khoản không được tạo."""
    with _mail_errors("Tài khoản chưa được tạo."), CredentialMailer() as mail:
        user = service.create_user(db, data, deliver=_deliverer(mail, "created"))
    audit_logger.info(
        "Admin created an account",
        extra={
            "event": "admin.user_created",
            "actor_id": admin.user_id,
            "target_user_id": user.user_id,
            "target_username": user.username,
            "role": user.role.value if user.role else None,
        },
    )
    return UserRead.model_validate(user)


@router.post("/bulk", response_model=BulkCreateResult)
def bulk_create_users(data: BulkCreateRequest, db: DbSession, admin: AdminUser):
    """Tạo theo danh sách: nhiều tài khoản sinh viên hoặc giảng viên, mật khẩu tự sinh và gửi
    thẳng vào email riêng của từng người. Dòng sai / trùng / gửi lỗi bị bỏ qua, các dòng còn
    lại vẫn được tạo."""
    with _mail_errors("Chưa tạo tài khoản nào."), CredentialMailer() as mail:
        result = service.bulk_create(db, data.role, data.users, _deliverer(mail, "created"))
    audit_logger.log(
        logging.WARNING if result.errors else logging.INFO,
        "Admin created accounts from list",
        extra={
            "event": "admin.users_bulk_created",
            "actor_id": admin.user_id,
            "role": data.role.value,
            "count": len(result.created),
            "invalid_rows": len(result.errors),
        },
    )
    return result


@router.get("/stats", response_model=UserStats)
def user_stats(db: DbSession, _: AdminUser):
    """Số liệu cho Dashboard quản trị: tài khoản theo vai trò, tài khoản mới, hoạt động phòng."""
    return service.stats(db)


@router.get("/{user_id}", response_model=UserRead)
def get_user(user_id: int, db: DbSession, _: AdminUser):
    return UserRead.model_validate(service.get_user(db, user_id))


@router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: int, data: UserUpdate, db: DbSession, admin: AdminUser):
    user = service.get_user(db, user_id)
    updated = service.update_user(db, user, data)
    audit_logger.info(
        "Admin updated account profile",
        extra={
            "event": "admin.user_updated",
            "actor_id": admin.user_id,
            "target_user_id": updated.user_id,
            "target_username": updated.username,
            "fields": sorted(data.model_dump(exclude_unset=True).keys()),
        },
    )
    return UserRead.model_validate(updated)


@router.post("/{user_id}/reset-password", response_model=UserRead)
def reset_password(user_id: int, db: DbSession, admin: AdminUser):
    """Cấp lại mật khẩu: mật khẩu mới gửi thẳng tới email người dùng. Gửi lỗi thì giữ mật khẩu
    cũ."""
    user = service.get_user(db, user_id)
    if not user.email:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Tài khoản chưa có email: cập nhật email trước khi cấp lại mật khẩu",
        )
    with _mail_errors("Mật khẩu cũ vẫn được giữ nguyên."), CredentialMailer() as mail:
        service.reset_password(db, user, _deliverer(mail, "reset"))
    audit_logger.warning(
        "Admin reset account password",
        extra={
            "event": "admin.user_password_reset",
            "actor_id": admin.user_id,
            "target_user_id": user.user_id,
            "target_username": user.username,
        },
    )
    return UserRead.model_validate(user)
