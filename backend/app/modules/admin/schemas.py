from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class MemberRoom(BaseModel):
    room_id: int
    code: str
    title: str
    joined_at: datetime | None


class UserAttempt(BaseModel):
    attempt_id: int
    room_id: int
    room_code: str
    room_title: str
    status: str | None
    start_at: datetime | None
    total_score: float | None
    violation_count: int


class UserActivity(BaseModel):
    available: bool
    rooms: list[MemberRoom]
    attempts: list[UserAttempt]


# ---------------------------------------------------------------- Nhật ký hệ thống


class RealtimeInfo(BaseModel):
    """Số liệu WebSocket của process hiện tại (RealtimeHub lưu kết nối trong bộ nhớ)."""

    connections: int
    peak_connections: int
    online_students: int
    active_rooms: int
    slow_disconnects: int
    connection_limit: int
    students_per_room_limit: int
    sandbox_concurrent_operations: int


class SystemLogEntry(BaseModel):
    timestamp: datetime
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    logger: str
    message: str
    event: str | None = None
    details: dict[str, object] = Field(default_factory=dict)
    exception: str | None = None


class SystemLogPage(BaseModel):
    available: bool
    total: int
    items: list[SystemLogEntry]
