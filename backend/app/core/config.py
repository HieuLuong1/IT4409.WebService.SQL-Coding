"""Cấu hình đọc từ biến môi trường / backend/.env (tên biến = tên field viết hoa)."""

import secrets
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "SQL Arena API"
    environment: Literal["development", "test", "production"] = "development"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173"  # nhiều origin: phân tách bằng dấu phẩy
    database_url: str
    sandbox_database_url: str = ""
    sandbox_admin_database_url: str = ""
    sandbox_admin_password: str = ""
    sandbox_max_concurrent_operations: int = Field(default=2, ge=1, le=32)
    sepolia_rpc_url: SecretStr = SecretStr("")
    sepolia_private_key: SecretStr = SecretStr("")
    # Giới hạn bảo vệ realtime của một process, không phải số đo sức tải thực tế.
    ws_max_connections: int = Field(default=1000, ge=1, le=100000)
    ws_max_students_per_room: int = Field(default=200, ge=1, le=100000)
    ws_queue_size: int = Field(default=64, ge=4, le=1024)

    # Xác thực (module auth)
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480  # 8 giờ; không lưu phiên trong DB
    remember_me_expire_days: int = 7  # khi tick "Ghi nhớ đăng nhập"

    # Gửi mật khẩu thẳng tới email người dùng (SMTP). Bắt buộc để tạo tài khoản / cấp lại mật khẩu.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""  # vd. "QueryX <no-reply@soict.hust.edu.vn>"; trống thì dùng SMTP_USERNAME
    smtp_starttls: bool = True
    smtp_timeout_seconds: int = Field(default=10, ge=1, le=60)
    frontend_url: str = "http://localhost:5173"  # đường dẫn đăng nhập ghi trong email
    # "Quên mật khẩu" ở trang đăng nhập: mỗi tên đăng nhập chỉ được yêu cầu 1 lần / khoảng này
    forgot_password_cooldown_seconds: int = Field(default=300, ge=0, le=86_400)

    # AI tạo câu hỏi trắc nghiệm ôn tập từ slide (Google Gemini). Trống key thì tắt tính năng AI.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    # Model dự phòng khi model chính quá tải / không có (cách nhau dấu phẩy, có thể để trống)
    gemini_fallback_models: str = "gemini-3.5-flash,gemini-3.5-flash-lite"
    ai_daily_limit: int = Field(default=3, ge=0, le=1000)  # số lần sinh viên tạo đề AI mỗi ngày

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and (self.smtp_from or self.smtp_username))

    @property
    def sepolia_configured(self) -> bool:
        return bool(
            self.sepolia_rpc_url.get_secret_value().strip()
            and self.sepolia_private_key.get_secret_value().strip()
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def _check_jwt_secret(self) -> "Settings":
        if len(self.jwt_secret_key) >= 32:
            return self
        if self.environment == "production":
            raise ValueError("JWT_SECRET_KEY phải dài ít nhất 32 ký tự khi chạy production")
        # Dev/test: tự sinh khoá tạm — token cũ mất hiệu lực mỗi lần khởi động lại
        self.jwt_secret_key = secrets.token_urlsafe(32)
        return self


settings = Settings()  # type: ignore[call-arg]
