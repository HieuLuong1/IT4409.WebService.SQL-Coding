from datetime import datetime, timedelta

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import generate_password, hash_password
from app.modules.users.models import Role, RoleRecord, Student, Teacher, User
from app.modules.users.schemas import (
    ActivityStats,
    BulkCreateResult,
    BulkRowResult,
    MajorCount,
    RoleCount,
    UserCreate,
    UserCreated,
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
    user, generated = _add_user(db, data)
    _commit_or_conflict(db)
    db.refresh(user)
    return user, generated


def _add_user(db: Session, data: UserCreate) -> tuple[User, str | None]:
    """Thêm user vào session (chưa commit)."""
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
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    since = now - timedelta(hours=23)
    try:
        row = db.execute(query).mappings().one()
        recent = db.scalars(
            text("SELECT submitted_at FROM submissions WHERE submitted_at >= :since"),
            {"since": since},
        ).all()
    except SQLAlchemyError:
        db.rollback()
        return None
    hourly = [0] * 24
    for submitted_at in recent:
        if isinstance(submitted_at, str):  # SQLite trả về chuỗi
            submitted_at = datetime.fromisoformat(submitted_at)
        index = int((submitted_at.replace(tzinfo=None) - since).total_seconds() // 3600)
        if 0 <= index < 24:
            hourly[index] += 1
    return ActivityStats(
        **{key: int(value or 0) for key, value in row.items()}, hourly_submissions=hourly
    )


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
        students_by_major=[
            MajorCount(major=major or "Chưa khai báo ngành", count=count)
            for major, count in db.execute(
                select(Student.major, func.count(Student.student_id))
                .group_by(Student.major)
                .order_by(func.count(Student.student_id).desc())
            ).all()
        ],
        activity=_activity_stats(db),
    )


# ---------------------------------------------------------------- Tạo tài khoản hàng loạt

_FIELD_LABELS = {
    "username": "Tên đăng nhập",
    "role": "Vai trò",
    "password": "Mật khẩu",
    "full_name": "Họ tên",
    "major": "Ngành",
    "identity_id": "Mã định danh",
    "gender": "Giới tính",
}
_ROLE_ALIASES = {
    "sinh viên": "student",
    "sinh vien": "student",
    "sv": "student",
    "giảng viên": "teacher",
    "giang vien": "teacher",
    "gv": "teacher",
}
_GENDER_ALIASES = {
    "male": "Male",
    "nam": "Male",
    "female": "Female",
    "nữ": "Female",
    "nu": "Female",
    "other": "Other",
    "khác": "Other",
    "khac": "Other",
}


def _normalize_row(raw: dict) -> dict:
    """Bỏ khoảng trắng, ô trống -> None, chấp nhận vai trò/giới tính viết bằng tiếng Việt."""
    row = {}
    for key, value in raw.items():
        if key not in _FIELD_LABELS:
            continue
        if isinstance(value, str):
            value = value.strip() or None
        row[key] = value
    if isinstance(row.get("role"), str):
        role = row["role"].lower()
        row["role"] = _ROLE_ALIASES.get(role, role)
    if isinstance(row.get("gender"), str):
        row["gender"] = _GENDER_ALIASES.get(row["gender"].lower(), row["gender"])
    return row


def _error_text(error) -> str:
    field = str(error["loc"][0]) if error["loc"] else ""
    label = _FIELD_LABELS.get(field, "Dòng")
    ctx = error.get("ctx", {})
    messages = {
        "missing": f"{label}: bắt buộc",
        "string_too_short": f"{label}: tối thiểu {ctx.get('min_length')} ký tự",
        "string_too_long": f"{label}: tối đa {ctx.get('max_length')} ký tự",
        "string_pattern_mismatch": f"{label}: chỉ gồm chữ không dấu, số và . _ -",
        "enum": f"{label}: phải là sinh viên hoặc giảng viên",
        "literal_error": f"{label}: phải là Nam / Nữ / Khác",
        "value_error": str(ctx.get("error", error["msg"])),
    }
    return messages.get(error["type"], f"{label}: {error['msg']}")


def _text(value) -> str | None:
    return value if isinstance(value, str) else None


def _ensure_room(db: Session, room_id: int) -> None:
    try:
        found = db.scalar(
            text("SELECT room_id FROM practice_rooms WHERE room_id = :id"), {"id": room_id}
        )
    except SQLAlchemyError:
        db.rollback()
        found = None
    if found is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Không tìm thấy phòng để ghi danh")


def bulk_create(
    db: Session, raw_rows: list[dict], *, dry_run: bool, room_id: int | None = None
) -> BulkCreateResult:
    """Kiểm tra từng dòng: định dạng, trùng trong file, trùng trong CSDL.
    dry_run=False chỉ tạo khi MỌI dòng hợp lệ, tất cả trong một transaction.
    room_id: ghi danh các SINH VIÊN vừa tạo vào phòng đó (practice_room_members)."""
    if room_id is not None:
        _ensure_room(db, room_id)
    results: list[BulkRowResult] = []
    valid_rows: list[UserCreate] = []
    seen_usernames: set[str] = set()
    seen_identities: set[str] = set()
    for index, raw in enumerate(raw_rows, start=1):
        row = _normalize_row(raw)
        errors: list[str] = []
        try:
            data = UserCreate.model_validate(row)
        except ValidationError as exc:
            data = None
            errors = [_error_text(error) for error in exc.errors()]
        if data is not None:
            if data.role == Role.ADMIN:
                errors.append("Không tạo tài khoản Admin hàng loạt")
            if data.username in seen_usernames:
                errors.append("Tên đăng nhập bị lặp trong file")
            elif get_by_username(db, data.username) is not None:
                errors.append("Tên đăng nhập đã tồn tại")
            seen_usernames.add(data.username)
            if data.identity_id:
                if data.identity_id in seen_identities:
                    errors.append("Mã định danh bị lặp trong file")
                elif db.scalar(
                    select(Teacher.teacher_id).where(Teacher.identity_id == data.identity_id)
                ):
                    errors.append("Mã định danh giảng viên đã tồn tại")
                seen_identities.add(data.identity_id)
            if not errors:
                valid_rows.append(data)
        username = _text(row.get("username"))
        results.append(
            BulkRowResult(
                row=index,
                username=username.lower() if username else None,
                role=_text(row.get("role")),
                full_name=_text(row.get("full_name")),
                errors=errors,
            )
        )
    invalid = sum(1 for result in results if result.errors)
    summary = BulkCreateResult(rows=results, valid=len(results) - invalid, invalid=invalid)
    if dry_run:
        return summary
    if invalid:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Còn {invalid} dòng lỗi. Sửa file rồi kiểm tra lại trước khi tạo tài khoản.",
        )
    created = [_add_user(db, data) for data in valid_rows]
    if room_id is not None:
        try:
            db.flush()  # cần user_id trước khi ghi danh
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Dữ liệu bị trùng với tài khoản khác"
            ) from None
        students = [user.user_id for user, _ in created if user.student is not None]
        if students:
            try:
                db.execute(
                    text("INSERT INTO practice_room_members (room_id, user_id) VALUES (:r, :u)"),
                    [{"r": room_id, "u": user_id} for user_id in students],
                )
            except SQLAlchemyError:
                db.rollback()
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, "Không ghi danh được sinh viên vào phòng"
                ) from None
    _commit_or_conflict(db)
    for user, password in created:
        db.refresh(user)
        summary.created.append(
            UserCreated(**UserRead.model_validate(user).model_dump(), initial_password=password)
        )
    return summary
