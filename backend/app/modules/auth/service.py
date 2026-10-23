from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.auth.models import RefreshToken
from app.modules.auth.schemas import (
    ChangePasswordRequest,
    CompleteProfileRequest,
    LoginRequest,
    TokenPair,
)
from app.modules.users import service as users_service
from app.modules.users.models import Role, User


def _as_utc(value: datetime) -> datetime:
    # SQLite (dùng khi test) trả datetime không kèm múi giờ; PostgreSQL trả kèm UTC
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


def authenticate(db: Session, data: LoginRequest) -> User:
    login = data.login.strip().lower()
    column = User.email if "@" in login else User.username
    user = db.scalar(select(User).where(column == login))

    ok, new_hash = verify_password(data.password, user.password_hash if user else None)
    # Cùng một thông báo cho "sai tài khoản" và "sai mật khẩu" để không lộ username tồn tại
    if user is None or not ok:
        raise _unauthorized("Tài khoản hoặc mật khẩu không đúng")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tài khoản đã bị khoá")
    if new_hash:
        user.password_hash = new_hash
    return user


def issue_tokens(db: Session, user: User) -> TokenPair:
    """Tạo access token + refresh token mới (một phiên đăng nhập) và commit."""
    now = datetime.now(UTC)
    refresh_token = generate_refresh_token()
    # Dọn các phiên đã hết hạn của user này
    db.execute(
        delete(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.expires_at < now),
        execution_options={"synchronize_session": False},
    )
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        )
    )
    db.commit()
    return TokenPair(
        access_token=create_access_token(user.id, {"role": user.role.value}),
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


def login(db: Session, data: LoginRequest) -> tuple[User, TokenPair]:
    user = authenticate(db, data)
    user.last_login_at = datetime.now(UTC)
    tokens = issue_tokens(db, user)
    db.refresh(user)
    return user, tokens


def refresh(db: Session, raw_token: str) -> TokenPair:
    """Đổi refresh token cũ lấy cặp token mới (rotation). Token cũ bị thu hồi ngay."""
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
    if token is None:
        raise _unauthorized("Refresh token không hợp lệ")
    if token.revoked_at is not None:
        # Token đã dùng rồi mà bị gửi lại -> có thể đã bị đánh cắp: thu hồi mọi phiên của user
        revoke_all_refresh_tokens(db, token.user_id)
        raise _unauthorized("Refresh token đã bị thu hồi, vui lòng đăng nhập lại")
    if _as_utc(token.expires_at) <= datetime.now(UTC):
        raise _unauthorized("Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại")

    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise _unauthorized("Tài khoản không còn hiệu lực")
    token.revoked_at = datetime.now(UTC)
    return issue_tokens(db, user)


def logout(db: Session, raw_token: str) -> None:
    """Thu hồi một phiên. Token không tồn tại cũng coi như thành công (idempotent)."""
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw_token), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    db.commit()


def revoke_all_refresh_tokens(db: Session, user_id: int) -> None:
    """Đăng xuất user khỏi mọi thiết bị (khoá tài khoản, đổi/cấp lại mật khẩu...)."""
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    db.commit()


def change_password(db: Session, user: User, data: ChangePasswordRequest) -> TokenPair:
    """Đổi mật khẩu, đăng xuất mọi phiên khác và trả cặp token mới cho phiên hiện tại."""
    ok, _ = verify_password(data.current_password, user.password_hash)
    if not ok:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mật khẩu hiện tại không đúng")
    if data.new_password == data.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mật khẩu mới phải khác mật khẩu cũ")
    user.password_hash = hash_password(data.new_password)
    user.must_change_password = False
    revoke_all_refresh_tokens(db, user.id)
    return issue_tokens(db, user)


def complete_profile(db: Session, user: User, data: CompleteProfileRequest) -> User:
    """Khai báo hồ sơ lần đầu. Sau đó chỉ Admin được sửa họ tên/CCCD."""
    if user.role == Role.ADMIN:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tài khoản Admin không cần khai báo hồ sơ")
    if user.profile_completed:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Hồ sơ đã được khai báo, liên hệ Admin nếu cần sửa"
        )
    users_service.ensure_unique(db, citizen_id=data.citizen_id, exclude_id=user.id)
    for field, value in data.model_dump().items():
        setattr(user, field, value)
    user.profile_completed_at = datetime.now(UTC)
    users_service.commit_or_conflict(db)
    db.refresh(user)
    return user
