"""Ghi log JSONL có xoay vòng vào storage/logs để Admin có thể tra cứu.

Thư mục storage được mount thành volume trong cấu hình Docker production. Không ghi token,
request body, mật khẩu hoặc connection string vào log. Nhật ký Admin ưu tiên sự kiện nghiệp vụ,
log vòng đời backend và request HTTP bất thường; request 2xx/3xx thông thường không được
ghi vào file.
"""

import json
import logging
import os
import re
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.paths import STORAGE_DIR

DEFAULT_LOG_DIR = STORAGE_DIR / "logs"
LOG_DIR = Path(os.getenv("APP_LOG_DIR", str(DEFAULT_LOG_DIR)))
LOG_FILE = LOG_DIR / "queryx.log"

_DETAIL_KEYS = (
    "event",
    "actor_id",
    "actor_username",
    "target_user_id",
    "target_username",
    "role",
    "environment",
    "count",
    "invalid_rows",
    "fields",
    "result",
    "method",
    "path",
    "status_code",
)

_ACCESS_STATUS_RE = re.compile(r'"\s+(\d{3})(?:\s|$)')


def _access_status(record: logging.LogRecord) -> int | None:
    """Lấy status code từ LogRecord Uvicorn, tương thích cả args và message đã format."""
    args = record.args
    if isinstance(args, tuple) and args:
        candidate = args[-1]
        if isinstance(candidate, int):
            return candidate
        if isinstance(candidate, str) and candidate.isdigit():
            return int(candidate)

    match = _ACCESS_STATUS_RE.search(record.getMessage())
    return int(match.group(1)) if match else None


class JsonLogFormatter(logging.Formatter):
    """Mỗi record một dòng JSON để API đọc an toàn và có thể lọc."""

    def format(self, record: logging.LogRecord) -> str:
        level = record.levelname
        if record.name == "uvicorn.access":
            status = _access_status(record)
            if status is not None and 400 <= status < 500:
                level = "WARNING"
            elif status is not None and status >= 500:
                level = "ERROR"

        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": level,
            "logger": record.name,
            "message": record.getMessage(),
        }
        details = {key: getattr(record, key) for key in _DETAIL_KEYS if hasattr(record, key)}
        if details:
            payload["details"] = details
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


class AdminLogNoiseFilter(logging.Filter):
    """Giữ log hữu ích cho Admin, loại auto-reloader và request HTTP thành công thông thường."""

    _DEV_WATCHERS = ("watchfiles", "watchgod")

    def filter(self, record: logging.LogRecord) -> bool:
        logger_name = record.name
        if any(
            logger_name == prefix or logger_name.startswith(f"{prefix}.")
            for prefix in self._DEV_WATCHERS
        ):
            return False

        if logger_name == "uvicorn.access":
            message = record.getMessage()
            # Không để thao tác tự làm mới trang nhật ký tạo log mới cho chính nó.
            if "/admin/logs" in message:
                return False

            status = _access_status(record)
            if status is not None:
                # Các lần polling 200/304 như /users/stats, /admin/rooms là lưu lượng bình thường.
                if 200 <= status < 400:
                    return False
                # Formatter và API đọc log sẽ hiển thị 4xx là WARNING, 5xx là ERROR.
                # Không thay đổi LogRecord để tránh ảnh hưởng handler console của Uvicorn.

        return True


def configure_app_logging() -> None:
    """Ghi log app + Uvicorn vào file xoay vòng, không cài handler trùng khi reload."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    file_handler = next(
        (
            handler
            for handler in logging.getLogger().handlers
            if getattr(handler, "_queryx_json_file", False)
        ),
        None,
    )
    if file_handler is None:
        file_handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(JsonLogFormatter())
        file_handler._queryx_json_file = True
        root = logging.getLogger()
        root.setLevel(min(root.level or logging.INFO, logging.INFO))
        root.addHandler(file_handler)

    # Thay filter cũ theo tên class để không nhân bản filter qua mỗi lần auto-reload.
    for old_filter in list(file_handler.filters):
        if old_filter.__class__.__name__ == "AdminLogNoiseFilter":
            file_handler.removeFilter(old_filter)
    file_handler.addFilter(AdminLogNoiseFilter())

    # Uvicorn access/error log có thể không propagate lên root.
    for name in ("uvicorn", "uvicorn.access"):
        target = logging.getLogger(name)
        if not any(getattr(handler, "_queryx_json_file", False) for handler in target.handlers):
            target.addHandler(file_handler)
