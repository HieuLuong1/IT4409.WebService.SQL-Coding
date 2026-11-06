"""Quản lý tài khoản — chỉ Admin. Đây là nơi "đăng ký" tài khoản cho giảng viên/sinh viên.
Không có API xoá: xoá users sẽ CASCADE xoá cả lượt làm bài và bài nộp của người đó."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import AdminUser
from app.modules.users import service
from app.modules.users.models import Role
from app.modules.users.schemas import UserCreate, UserCreated, UserPage, UserRead, UserUpdate

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=UserPage)
def list_users(
    db: DbSession,
    _: AdminUser,
    role: Role | None = None,
    q: Annotated[
        str | None, Query(max_length=100, description="Tìm theo tên đăng nhập/họ tên")
    ] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    items, total = service.list_users(db, role=role, q=q, offset=offset, limit=limit)
    return UserPage(items=[UserRead.model_validate(u) for u in items], total=total)


@router.post("", response_model=UserCreated, status_code=status.HTTP_201_CREATED)
def create_user(data: UserCreate, db: DbSession, _: AdminUser):
    user, generated = service.create_user(db, data)
    return UserCreated(**UserRead.model_validate(user).model_dump(), initial_password=generated)


@router.get("/{user_id}", response_model=UserRead)
def get_user(user_id: int, db: DbSession, _: AdminUser):
    return UserRead.model_validate(service.get_user(db, user_id))


@router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: int, data: UserUpdate, db: DbSession, _: AdminUser):
    return UserRead.model_validate(service.update_user(db, service.get_user(db, user_id), data))


@router.post("/{user_id}/reset-password", response_model=UserCreated)
def reset_password(user_id: int, db: DbSession, _: AdminUser):
    user = service.get_user(db, user_id)
    new_password = service.reset_password(db, user)
    return UserCreated(**UserRead.model_validate(user).model_dump(), initial_password=new_password)
