from datetime import datetime
from typing import Literal

from pydantic import BaseModel

# live: đang diễn ra · upcoming: sắp diễn ra · ended: đã kết thúc
# practice: phòng luyện tập không giới hạn giờ · closed: giảng viên đã đóng phòng
RoomPhase = Literal["live", "upcoming", "ended", "practice", "closed"]


class AdminRoom(BaseModel):
    id: int
    code: str
    title: str
    description: str | None
    visibility: str | None
    status: str | None
    kind: Literal["exam", "practice"]
    phase: RoomPhase
    duration: int | None
    start_time: datetime | None
    end_time: datetime | None
    created_at: datetime | None
    database_name: str | None
    question_count: int
    member_count: int
    attempts: int
    attempts_in_progress: int
    attempts_submitted: int
    violation_attempts: int  # lượt có ít nhất 1 lần vi phạm
    flagged_attempts: int  # lượt bị đánh dấu (>= 3 lần vi phạm)
    submissions: int
    correct_submissions: int
    last_activity_at: datetime | None


class RoomOverview(BaseModel):
    # False khi CSDL chưa có các bảng phòng / lượt làm bài
    available: bool
    items: list[AdminRoom]


class ViolationItem(BaseModel):
    attempt_id: int
    room_id: int
    room_code: str
    room_title: str
    user_id: int
    username: str
    full_name: str | None
    violation_count: int
    status: str | None
    start_at: datetime | None
    end_at: datetime | None
    total_score: float | None


class ViolationPage(BaseModel):
    available: bool
    total: int
    items: list[ViolationItem]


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
