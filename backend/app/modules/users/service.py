from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import generate_password, hash_password
from app.modules.users.models import Role, User
from app.modules.users.schemas import UserCreate, UserUpdate


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài khoản")
    return user


def list_users(
    db: Session,
    *,
    role: Role | None = None,
    is_active: bool | None = None,
    q: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[User], int]:
    stmt = select(User)
    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if q:
        pattern = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                User.username.like(pattern),
                User.email.like(pattern),
                func.lower(User.full_name).like(pattern),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(stmt.order_by(User.id).offset(offset).limit(limit))
    return list(users), total


def ensure_unique(
    db: Session,
    *,
    username: str | None = None,
    email: str | None = None,
    citizen_id: str | None = None,
    exclude_id: int | None = None,
) -> None:
    """Báo lỗi 409 rõ ràng thay vì để CSDL ném IntegrityError."""
    checks = [
        (User.username, username, "Username đã tồn tại"),
        (User.email, email, "Email đã được sử dụng"),
        (User.citizen_id, citizen_id, "Số CCCD đã được sử dụng"),
    ]
    for column, value, message in checks:
        if value is None:
            continue
        stmt = select(User.id).where(column == value)
        if exclude_id is not None:
            stmt = stmt.where(User.id != exclude_id)
        if db.scalar(stmt) is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, message)


def commit_or_conflict(db: Session) -> None:
    """Commit; nếu 2 request cùng lúc vượt qua ensure_unique thì CSDL chặn -> trả 409."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Dữ liệu bị trùng với tài khoản khác"
        ) from None


def create_user(
    db: Session, data: UserCreate, *, must_change_password: bool = True
) -> tuple[User, str | None]:
    """Trả về (user, mật khẩu tạm nếu hệ thống tự sinh)."""
    ensure_unique(db, username=data.username, email=data.email)
    generated = generate_password() if data.password is None else None
    user = User(
        username=data.username,
        email=data.email,
        role=data.role,
        full_name=data.full_name,
        password_hash=hash_password(data.password or generated),
        is_active=True,
        must_change_password=must_change_password,
    )
    db.add(user)
    commit_or_conflict(db)
    db.refresh(user)
    return user, generated


def update_user(db: Session, user: User, data: UserUpdate, *, actor: User) -> User:
    changes = data.model_dump(exclude_unset=True)
    if user.id == actor.id and (
        changes.get("is_active") is False or ("role" in changes and changes["role"] != Role.ADMIN)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Không thể tự khoá hoặc tự hạ quyền tài khoản của mình"
        )
    ensure_unique(
        db, email=changes.get("email"), citizen_id=changes.get("citizen_id"), exclude_id=user.id
    )
    for field, value in changes.items():
        setattr(user, field, value)
    commit_or_conflict(db)
    db.refresh(user)
    return user


def reset_password(db: Session, user: User) -> str:
    """Admin cấp lại mật khẩu tạm; người dùng phải đổi ở lần đăng nhập tiếp theo."""
    new_password = generate_password()
    user.password_hash = hash_password(new_password)
    user.must_change_password = True
    db.commit()
    db.refresh(user)
    return new_password
