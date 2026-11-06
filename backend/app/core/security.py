"""Hàm bảo mật dùng chung: hash mật khẩu, tạo/giải mã access token (JWT).
Không phụ thuộc CSDL — logic đăng nhập nằm ở modules/auth."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import settings

# Hash mới dùng Argon2id; vẫn đọc được bcrypt ($2b$...) như dữ liệu mẫu của nhóm
_password_hash = PasswordHash((Argon2Hasher(), BcryptHasher()))
# Hash giả để verify khi username không tồn tại -> thời gian phản hồi như nhau
_DUMMY_HASH = _password_hash.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str | None) -> tuple[bool, str | None]:
    """Trả về (đúng/sai, hash mới nếu nên băm lại bằng Argon2)."""
    if password_hash is None:
        _password_hash.verify(password, _DUMMY_HASH)
        return False, None
    try:
        return _password_hash.verify_and_update(password, password_hash)
    except (UnknownHashError, ValueError):
        return False, None  # chuỗi trong DB không phải hash hợp lệ


def generate_password(length: int = 12) -> str:
    """Mật khẩu tạm Admin cấp cho người dùng (bỏ ký tự dễ nhầm)."""
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def create_access_token(
    subject: str | int, expires_in: timedelta, extra_claims: dict[str, Any] | None = None
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(subject),
        "type": "access",
        "iat": now,
        "exp": now + expires_in,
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
