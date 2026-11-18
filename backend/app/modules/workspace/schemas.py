from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DatabaseInput(Payload):
    id: int | None = None
    schemaName: str = Field(min_length=1, max_length=100, pattern=r"^[a-z_][a-z0-9_]*$")
    note: str = Field(default="", max_length=5000)


class QuestionInput(Payload):
    id: int | None = None
    content: str = Field(min_length=1, max_length=20000)
    referenceSql: str = Field(default="", max_length=20000)
    expectedResult: JsonValue = None
    points: Decimal = Field(default=0, ge=0, le=999.99, decimal_places=2)
    order: int = Field(ge=1)
    unlock: bool = False


class RoomInput(Payload):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=10000)
    visibility: Literal["public", "private"] = "public"
    status: Literal["open", "paused", "closed"] = "open"
    duration: int | None = Field(default=None, ge=1, le=10080)
    startsAt: datetime | None = None
    endsAt: datetime | None = None
    databases: list[DatabaseInput] = Field(default_factory=list, max_length=1)
    questions: list[QuestionInput] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def validate_relations(self):
        if (
            self.startsAt
            and self.endsAt
            and ((self.startsAt.tzinfo is None) != (self.endsAt.tzinfo is None))
        ):
            raise ValueError("Giờ bắt đầu và kết thúc phải cùng có hoặc cùng không có timezone.")
        if self.startsAt and self.endsAt and self.endsAt <= self.startsAt:
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu.")
        if sum(q.points for q in self.questions) > Decimal("999.99"):
            raise ValueError("Tổng điểm của phòng không được vượt 999.99.")
        for records in (self.databases, self.questions):
            ids = [record.id for record in records if record.id is not None]
            if len(ids) != len(set(ids)):
                raise ValueError("ID bị trùng trong dữ liệu gửi lên.")
        names = [db.schemaName for db in self.databases]
        orders = [q.order for q in self.questions]
        if len(names) != len(set(names)) or len(orders) != len(set(orders)):
            raise ValueError("Tên schema hoặc thứ tự câu hỏi bị trùng.")
        return self


class JoinInput(Payload):
    userId: int | None = Field(default=None, ge=1)
    databaseId: int | None = Field(default=None, ge=1)
    code: str = Field(default="", max_length=50)


class JoinByCodeInput(Payload):
    code: str = Field(min_length=1, max_length=50)


class SubmissionInput(Payload):
    userId: int | None = Field(default=None, ge=1)
    questionId: int = Field(ge=1)
    query: str = Field(min_length=1, max_length=20000)


class GradeInput(Payload):
    score: Decimal = Field(ge=0, le=999.99, decimal_places=2)
