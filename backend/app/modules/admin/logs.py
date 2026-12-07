"""Đọc nhật ký ứng dụng cho giao diện Admin. Endpoint chỉ đọc file log, không lộ đường dẫn."""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from app.core.app_logging import LOG_FILE
from app.modules.admin.schemas import SystemLogEntry, SystemLogPage

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
_INTERNAL_LOGGER_PREFIXES = ("watchfiles", "watchgod")
_ACCESS_STATUS_RE = re.compile(r'"\s+(\d{3})(?:\s|$)')


def _access_status(message: str) -> int | None:
    match = _ACCESS_STATUS_RE.search(message)
    return int(match.group(1)) if match else None


def _is_internal_noise(logger: str, message: str) -> bool:
    """Lọc cả log cũ để bảng không bị tràn bởi watcher và request polling 2xx/3xx."""
    if any(
        logger == prefix or logger.startswith(f"{prefix}.") for prefix in _INTERNAL_LOGGER_PREFIXES
    ):
        return True

    if logger == "uvicorn.access":
        if "/admin/logs" in message:
            return True
        status = _access_status(message)
        # Lọc các bản ghi thành công đã ghi trước khi AdminLogNoiseFilter được triển khai.
        if status is not None and 200 <= status < 400:
            return True

    return False


def _display_level(logger: str, message: str, raw_level: str) -> str:
    """Chuẩn hóa mức độ cho các access log cũ vốn đều được Uvicorn ghi ở INFO."""
    if logger == "uvicorn.access":
        status = _access_status(message)
        if status is not None:
            if 400 <= status < 500:
                return "WARNING"
            if status >= 500:
                return "ERROR"
    return raw_level.upper()


def _log_files() -> list[Path]:
    # File hiện tại trước, sau đó đến các file archive do RotatingFileHandler tạo.
    candidates = [LOG_FILE, *(LOG_FILE.with_name(f"{LOG_FILE.name}.{i}") for i in range(1, 6))]
    return [path for path in candidates if path.is_file()]


def read_logs(
    *, level: LogLevel | None = None, q: str | None = None, limit: int = 100, offset: int = 0
) -> SystemLogPage:
    files = _log_files()
    if not files:
        return SystemLogPage(available=False, items=[], total=0)

    entries: list[SystemLogEntry] = []
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                raw = json.loads(line)
                timestamp = datetime.fromisoformat(raw["timestamp"])
                raw_details = raw.get("details")
                details = raw_details if isinstance(raw_details, dict) else {}
                logger = str(raw.get("logger", "application"))
                message = str(raw.get("message", ""))
                if _is_internal_noise(logger, message):
                    continue
                display_level = _display_level(logger, message, str(raw.get("level", "INFO")))
                entry = SystemLogEntry(
                    timestamp=timestamp,
                    level=display_level,
                    logger=logger,
                    message=message,
                    event=details.get("event"),
                    details=details,
                    exception=raw.get("exception"),
                )
            except (ValueError, TypeError, KeyError):
                continue
            if level and entry.level != level:
                continue
            if q:
                query = q.casefold()
                searchable = " ".join(
                    [
                        entry.logger,
                        entry.message,
                        entry.event or "",
                        json.dumps(entry.details, ensure_ascii=False),
                    ]
                ).casefold()
                if query not in searchable:
                    continue
            entries.append(entry)

    entries.sort(key=lambda item: item.timestamp, reverse=True)
    total = len(entries)
    return SystemLogPage(available=True, items=entries[offset : offset + limit], total=total)
