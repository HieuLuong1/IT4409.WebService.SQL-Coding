from collections.abc import Callable
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import generate_password, hash_password
from app.integrations.mailer import MailError
from app.modules.users.models import Role, RoleRecord, Student, Teacher, User
from app.modules.users.schemas import (
    AccountCreate,
    ActivityStats,
    BulkCreateResult,
    BulkRowError,
    BulkUserRow,
    RoleCount,
    UserCreate,
    UserRead,
    UserStats,
    UserUpdate,
)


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
                func.lower(User.email).like(pattern),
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
    email: str | None = None,
    identity_id: str | None = None,
    exclude_id: int | None = None,
) -> None:
    """Báo lỗi 409 rõ ràng thay vì để CSDL ném IntegrityError."""
    if username is not None and get_by_username(db, username) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tên đăng nhập đã tồn tại")
    if email is not None and _email_taken(db, email, exclude_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email đã được dùng cho tài khoản khác")
    if identity_id is not None:
        stmt = select(Teacher.teacher_id).where(Teacher.identity_id == identity_id)
        if exclude_id is not None:
            stmt = stmt.where(Teacher.teacher_id != exclude_id)
        if db.scalar(stmt) is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Mã định danh giảng viên đã tồn tại")


def _email_taken(db: Session, email: str, exclude_id: int | None = None) -> bool:
    stmt = select(User.user_id).where(func.lower(User.email) == email.lower())
    if exclude_id is not None:
        stmt = stmt.where(User.user_id != exclude_id)
    return db.scalar(stmt) is not None


def _commit_or_conflict(db: Session) -> None:
    """Commit; nếu 2 request cùng lúc vượt qua _ensure_unique thì CSDL chặn -> trả 409."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Dữ liệu bị trùng với tài khoản khác"
        ) from None


# Gửi mật khẩu bản rõ (vừa sinh, chưa hash) tới người dùng; lỗi -> MailError
Deliver = Callable[[User, str], None]


def create_user(
    db: Session, data: UserCreate, *, password: str | None = None, deliver: Deliver | None = None
) -> User:
    """Ghi users + teachers/students trong cùng một transaction.

    Không truyền password: hệ thống sinh mật khẩu và gọi deliver (gửi email) TRƯỚC khi commit;
    gửi lỗi thì huỷ, không để lại tài khoản mà người dùng không biết mật khẩu."""
    _ensure_unique(db, username=data.username, email=data.email, identity_id=data.identity_id)
    plain = password or generate_password()
    user = _add_user(db, data, plain)
    if deliver is not None:
        try:
            db.flush()  # lỗi ràng buộc lộ ra trước khi gửi thư
            deliver(user, plain)
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Dữ liệu bị trùng với tài khoản khác"
            ) from None
        except BaseException:
            db.rollback()
            raise
    _commit_or_conflict(db)
    db.refresh(user)
    return user


def _add_user(db: Session, data: UserCreate, password: str) -> User:
    """Thêm user (+ hồ sơ giảng viên/sinh viên) vào session, chưa commit."""
    user = User(
        username=data.username,
        email=data.email,
        password_hash=hash_password(password),
        role_record=get_or_create_role(db, data.role),
    )
    if data.role == Role.TEACHER:
        user.teacher = Teacher(
            fullname=data.full_name, identity_id=data.identity_id, gender=data.gender
        )
    elif data.role == Role.STUDENT:
        user.student = Student(fullname=data.full_name, major=data.major)
    db.add(user)
    return user


def update_user(db: Session, user: User, data: UserUpdate) -> User:
    changes = data.model_dump(exclude_unset=True)
    if "email" in changes:  # email nằm ở bảng users: sửa được cho mọi vai trò
        email = changes.pop("email")
        if email is not None:
            _ensure_unique(db, email=email, exclude_id=user.user_id)
        user.email = email
    profile = user.teacher or user.student
    if profile is None:
        if changes:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "Tài khoản Admin không có hồ sơ để sửa"
            )
        _commit_or_conflict(db)
        db.refresh(user)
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


def reset_password(db: Session, user: User, deliver: Deliver) -> None:
    """Admin cấp lại mật khẩu: sinh mật khẩu mới, gửi thẳng vào email của người dùng rồi mới
    lưu. Gửi lỗi thì giữ nguyên mật khẩu cũ. Admin không nhìn thấy mật khẩu."""
    new_password = generate_password()
    user.password_hash = hash_password(new_password)
    try:
        deliver(user, new_password)
    except BaseException:
        db.rollback()
        raise
    db.commit()


# ---------------------------------------------------------------- Thống kê cho Dashboard


def _activity_stats(db: Session) -> ActivityStats | None:
    """Đếm phòng / lượt làm bài / bài nộp từ các bảng của setup.sql.
    Trả về None nếu CSDL chưa có các bảng này (ví dụ test chỉ dựng bảng người dùng)."""
    query = text(
        """
        SELECT
          (SELECT COUNT(*) FROM practice_rooms) AS rooms,
          (SELECT COUNT(*) FROM practice_rooms WHERE LOWER(status) = 'open') AS open_rooms,
          (SELECT COUNT(*) FROM practice_rooms WHERE LOWER(visibility) = 'private')
            AS private_rooms,
          (SELECT COUNT(*) FROM practice_attempts) AS attempts,
          (SELECT COUNT(*) FROM practice_attempts WHERE status = 'in_progress')
            AS attempts_in_progress,
          (SELECT COUNT(*) FROM practice_attempts WHERE violation_count >= 3)
            AS flagged_attempts,
          (SELECT COUNT(*) FROM submissions) AS submissions,
          (SELECT COUNT(*) FROM submissions WHERE is_correct) AS correct_submissions
        """
    )
    try:
        row = db.execute(query).mappings().one()
    except SQLAlchemyError:
        db.rollback()
        return None
    return ActivityStats(**{key: int(value or 0) for key, value in row.items()})


def stats(db: Session, *, recent_limit: int = 6) -> UserStats:
    role_name = func.lower(func.trim(RoleRecord.role_name))
    rows = db.execute(
        select(role_name, func.count(User.user_id)).join(User.role_record).group_by(role_name)
    ).all()
    counts = {name: count for name, count in rows}
    since = datetime.now() - timedelta(days=7)
    return UserStats(
        total=sum(counts.values()),
        by_role=RoleCount(**{role.value: counts.get(role.value, 0) for role in Role}),
        created_last_7_days=db.scalar(
            select(func.count(User.user_id)).where(User.created_at >= since)
        )
        or 0,
        recent=[
            UserRead.model_validate(user)
            for user in db.scalars(
                select(User)
                .order_by(User.created_at.desc(), User.user_id.desc())
                .limit(recent_limit)
            ).unique()
        ],
        activity=_activity_stats(db),
    )


# ---------------------------------------------------------------- Tạo theo danh sách

_FIELD_LABELS = {
    "username": "Tên đăng nhập",
    "mssv": "MSSV",
    "email": "Email",
    "full_name": "Họ tên",
    "major": "Ngành",
    "identity_id": "Mã giảng viên",
}


def _error_text(error) -> str:
    field = str(error["loc"][0]) if error["loc"] else ""
    label = _FIELD_LABELS.get(field, "Dòng")
    ctx = error.get("ctx", {})
    if field == "email" and error["type"] == "value_error":
        return "Email: không đúng định dạng"
    messages = {
        "missing": f"{label}: bắt buộc",
        "string_too_short": f"{label}: tối thiểu {ctx.get('min_length')} ký tự",
        "string_too_long": f"{label}: tối đa {ctx.get('max_length')} ký tự",
        "string_pattern_mismatch": f"{label}: chỉ gồm chữ không dấu, số và . _ -",
        "value_error": str(ctx.get("error", error["msg"])),
    }
    return messages.get(error["type"], f"{label}: {error['msg']}")


def _row_problems(db: Session, data: AccountCreate, seen: dict[str, set[str]]) -> list[str]:
    """Trùng với dòng trước trong danh sách hoặc với tài khoản đã có trong CSDL."""
    problems: list[str] = []
    if data.username in seen["username"]:
        problems.append("Trùng tên đăng nhập với dòng trước trong danh sách")
    elif get_by_username(db, data.username) is not None:
        problems.append("Tên đăng nhập đã tồn tại")
    # Email sinh viên sinh từ tên đăng nhập: trùng tên đăng nhập thì không báo trùng email nữa
    if data.email and not problems:
        if data.email in seen["email"]:
            problems.append("Trùng email với dòng trước trong danh sách")
        elif _email_taken(db, data.email):
            problems.append("Email đã được dùng cho tài khoản khác")
    if data.identity_id:
        if data.identity_id in seen["identity_id"]:
            problems.append("Trùng mã giảng viên với dòng trước trong danh sách")
        elif db.scalar(select(Teacher.teacher_id).where(Teacher.identity_id == data.identity_id)):
            problems.append("Mã giảng viên đã tồn tại")
    return problems


def bulk_create(
    db: Session, role: Role, rows: list[BulkUserRow], deliver: Deliver
) -> BulkCreateResult:
    """Tạo nhiều tài khoản cùng vai trò; mật khẩu tự sinh và gửi thẳng tới email từng người.

    Dòng sai định dạng / trùng (trong danh sách hoặc với CSDL) / gửi email lỗi bị BỎ QUA và
    báo lỗi theo dòng; các dòng còn lại vẫn được tạo. Mỗi dòng ghi trong một savepoint riêng:
    gửi email lỗi hoặc trùng phát sinh lúc ghi (2 Admin tạo cùng lúc) chỉ huỷ dòng đó."""
    errors: list[BulkRowError] = []
    created: list[User] = []
    seen: dict[str, set[str]] = {"username": set(), "email": set(), "identity_id": set()}
    for index, row in enumerate(rows, start=1):
        full_name = row.full_name.strip() or None
        extra = row.extra.strip() or None
        if role == Role.STUDENT:
            # Cột 1 là MSSV; tên đăng nhập + email sinh theo quy tắc HUST
            payload = {"mssv": row.username.strip(), "role": role, "full_name": full_name}
            payload["major"] = extra
        else:
            payload = {
                "username": row.username.strip(),
                "role": role,
                "email": row.email.strip() or None,
                "full_name": full_name,
                "identity_id": extra,
            }
        try:
            data = AccountCreate.model_validate(payload)
        except ValidationError as exc:
            messages = [_error_text(error) for error in exc.errors()]
            errors.append(BulkRowError(row=index, username=row.username, errors=messages))
            continue
        problems = _row_problems(db, data, seen)
        if problems:
            errors.append(BulkRowError(row=index, username=data.username, errors=problems))
            continue
        password = generate_password()
        try:
            with db.begin_nested():
                user = _add_user(db, data, password)
                db.flush()
                deliver(user, password)
        except IntegrityError:
            errors.append(
                BulkRowError(
                    row=index, username=data.username, errors=["Trùng với tài khoản vừa được tạo"]
                )
            )
            continue
        except MailError as exc:
            message = f"Không gửi được email: {exc}"
            errors.append(BulkRowError(row=index, username=data.username, errors=[message]))
            continue
        seen["username"].add(data.username)
        if data.email:
            seen["email"].add(data.email)
        if data.identity_id:
            seen["identity_id"].add(data.identity_id)
        created.append(user)
    _commit_or_conflict(db)
    for user in created:
        db.refresh(user)
    return BulkCreateResult(
        created=[UserRead.model_validate(user) for user in created], errors=errors
    )
