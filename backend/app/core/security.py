"""Hàm bảo mật dùng chung: hash mật khẩu (Argon2), tạo/giải mã access token (JWT),
sinh refresh token ngẫu nhiên. Không phụ thuộc CSDL — logic phiên đăng nhập nằm ở modules/auth."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

_password_hash = PasswordHash.recommended()  # Argon2id
# Hash giả để verify khi username không tồn tại -> thời gian phản hồi như nhau
_DUMMY_HASH = _password_hash.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str | None) -> tuple[bool, str | None]:
    """Trả về (đúng/sai, hash mới nếu cần băm lại theo tham số mới)."""
    if password_hash is None:
        _password_hash.verify(password, _DUMMY_HASH)
        return False, None
    return _password_hash.verify_and_update(password, password_hash)


def generate_password(length: int = 12) -> str:
    """Mật khẩu tạm Admin cấp cho người dùng (bỏ ký tự dễ nhầm)."""
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def create_access_token(subject: str | int, extra_claims: dict[str, Any] | None = None) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(subject),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        **(extra_claims or {}),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Trả về payload, hoặc None nếu token sai chữ ký / hết hạn / không phải access token."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "type"]},
        )
    except jwt.PyJWTError:
        return None
    return payload if payload.get("type") == "access" else None


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    """Chỉ lưu SHA-256 của refresh token trong CSDL (token đủ ngẫu nhiên nên không cần salt)."""
    return hashlib.sha256(token.encode()).hexdigest()
