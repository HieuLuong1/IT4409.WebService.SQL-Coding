from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import generate_password, hash_password
from app.modules.users.models import Role, RoleRecord, Student, Teacher, User
from app.modules.users.schemas import UserCreate, UserUpdate


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài khoản")
    return user


def get_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.username) == username.strip().lower()))


def get_or_create_role(db: Session, role: Role) -> RoleRecord:
    """Tìm dòng trong bảng roles (không phân biệt hoa thường); thiếu thì tạo, ví dụ khi DB
    mới chỉ nạp setup.sql mà chưa nạp mockdata.sql."""
    record = db.scalar(select(RoleRecord).where(func.lower(RoleRecord.role_name) == role.value))
    if record is None:
        record = RoleRecord(role_name=role.db_name)
        db.add(record)
        db.flush()
    return record


def list_users(
    db: Session,
    *,
    role: Role | None = None,
    q: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[User], int]:
    stmt = select(User).join(User.role_record).outerjoin(User.teacher).outerjoin(User.student)
    if role is not None:
        stmt = stmt.where(func.lower(RoleRecord.role_name) == role.value)
    if q:
        pattern = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(User.username).like(pattern),
                func.lower(Teacher.fullname).like(pattern),
                func.lower(Student.fullname).like(pattern),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(stmt.order_by(User.user_id).offset(offset).limit(limit)).unique()
    return list(users), total


def _ensure_unique(
    db: Session,
    *,
    username: str | None = None,
    identity_id: str | None = None,
    exclude_id: int | None = None,
) -> None:
    """Báo lỗi 409 rõ ràng thay vì để CSDL ném IntegrityError."""
    if username is not None and get_by_username(db, username) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tên đăng nhập đã tồn tại")
    if identity_id is not None:
        stmt = select(Teacher.teacher_id).where(Teacher.identity_id == identity_id)
        if exclude_id is not None:
            stmt = stmt.where(Teacher.teacher_id != exclude_id)
        if db.scalar(stmt) is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Mã định danh giảng viên đã tồn tại")


def _commit_or_conflict(db: Session) -> None:
    """Commit; nếu 2 request cùng lúc vượt qua _ensure_unique thì CSDL chặn -> trả 409."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Dữ liệu bị trùng với tài khoản khác"
        ) from None


def create_user(db: Session, data: UserCreate) -> tuple[User, str | None]:
    """Ghi users + teachers/students trong cùng một transaction.
    Trả về (user, mật khẩu tạm nếu hệ thống tự sinh)."""
    _ensure_unique(db, username=data.username, identity_id=data.identity_id)
    generated = generate_password() if data.password is None else None
    user = User(
        username=data.username,
        password_hash=hash_password(data.password or generated),
        role_record=get_or_create_role(db, data.role),
    )
    if data.role == Role.TEACHER:
        user.teacher = Teacher(
            fullname=data.full_name, identity_id=data.identity_id, gender=data.gender
        )
    elif data.role == Role.STUDENT:
        user.student = Student(fullname=data.full_name, major=data.major)
    db.add(user)
    _commit_or_conflict(db)
    db.refresh(user)
    return user, generated


def update_user(db: Session, user: User, data: UserUpdate) -> User:
    changes = data.model_dump(exclude_unset=True)
    profile = user.teacher or user.student
    if profile is None:
        if changes:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "Tài khoản Admin không có hồ sơ để sửa"
            )
        return user
    allowed = {"full_name", "major"} if user.student else {"full_name", "identity_id", "gender"}
    invalid = set(changes) - allowed
    if invalid:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Không sửa được {', '.join(sorted(invalid))} cho vai trò này",
        )
    if changes.get("full_name") is None:
        changes.pop("full_name", None)  # fullname NOT NULL trong DB
    _ensure_unique(db, identity_id=changes.get("identity_id"), exclude_id=user.user_id)
    for field, value in changes.items():
        setattr(profile, "fullname" if field == "full_name" else field, value)
    _commit_or_conflict(db)
    db.refresh(user)
    return user


def set_password(db: Session, user: User, password: str) -> None:
    user.password_hash = hash_password(password)
    db.commit()


def reset_password(db: Session, user: User) -> str:
    """Admin cấp lại mật khẩu tạm và gửi cho người dùng."""
    new_password = generate_password()
    set_password(db, user, new_password)
    return new_password
