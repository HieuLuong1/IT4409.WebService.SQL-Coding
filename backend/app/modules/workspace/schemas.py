from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DatabaseInput(Payload):
    id: int | None = None
    databaseName: str = Field(min_length=1, max_length=63, pattern=r"^[a-z_][a-z0-9_]*$")
    note: str = Field(default="", max_length=5000)


class QuestionInput(Payload):
    id: int | None = None
    content: str = Field(min_length=1, max_length=20000)
    referenceSql: str = Field(default="", max_length=20000)
    expectedResult: JsonValue = None
    points: Decimal = Field(default=0, ge=0, le=999.99, decimal_places=2)
    order: int = Field(ge=1)
    unlock: bool = False


class BankQuestionCreate(QuestionInput):
    databaseId: int = Field(gt=0)


class BankQuestionPreview(Payload):
    databaseId: int = Field(gt=0)
    query: str = Field(min_length=1, max_length=20000)
    order: int = Field(ge=1)
    questionId: int | None = Field(default=None, gt=0)


class SqlSource(Payload):
    ddl: str = Field(default="", max_length=100000)
    seed: str = Field(default="", max_length=100000)
    ddlFile: str | None = None
    seedFile: str | None = None


class RoomDesign(Payload):
    mode: Literal["practice", "exam", "unclassified"] = "unclassified"
    topic: str = Field(default="", max_length=2000)
    creatorName: str = Field(default="", max_length=255)
    questionCount: int | None = Field(default=None, ge=0, le=200)
    databaseSql: dict[str, SqlSource] = Field(default_factory=dict, max_length=20)


class PreviewInput(Payload):
    databaseId: int | None = None
    databaseName: str = "preview"
    ddl: str = Field(default="", max_length=100000)
    seed: str = Field(default="", max_length=100000)
    query: str = Field(min_length=1, max_length=20000)


class RoomInput(Payload):
    design: RoomDesign | None = None
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=10000)
    visibility: Literal["public", "private"] = "public"
    status: Literal["open", "paused", "closed"] = "open"
    duration: int | None = Field(default=None, ge=1, le=10080)
    startsAt: datetime | None = None
    endsAt: datetime | None = None
    databases: list[DatabaseInput] = Field(default_factory=list, max_length=1)
    questions: list[QuestionInput] = Field(default_factory=list, max_length=0)

    @model_validator(mode="after")
    def validate_relations(self):
        if self.duration is not None and (self.startsAt is None or self.endsAt is None):
            raise ValueError("Phòng thi cần giờ bắt đầu, giờ kết thúc và thời lượng làm bài.")
        if self.duration is None and (self.startsAt is not None or self.endsAt is not None):
            raise ValueError("Phòng luyện tập không có lịch thi. Hãy xóa lịch hoặc đặt thời lượng.")
        if (
            self.startsAt
            and self.endsAt
            and ((self.startsAt.tzinfo is None) != (self.endsAt.tzinfo is None))
        ):
            raise ValueError("Giờ bắt đầu và kết thúc phải dùng cùng định dạng timezone.")
        if self.startsAt and self.endsAt and self.endsAt <= self.startsAt:
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu.")
        for records in (self.databases, self.questions):
            ids = [record.id for record in records if record.id is not None]
            if len(ids) != len(set(ids)):
                raise ValueError("ID bị trùng trong dữ liệu gửi lên.")
        names = [db.databaseName for db in self.databases]
        orders = [q.order for q in self.questions]
        if len(names) != len(set(names)) or len(orders) != len(set(orders)):
            raise ValueError("Tên schema hoặc thứ tự câu hỏi bị trùng.")
        return self


class JoinInput(Payload):
    userId: int | None = Field(default=None, gt=0)
    databaseId: int | None = Field(default=None, gt=0)
    code: str = Field(default="", max_length=50)


class JoinByCodeInput(Payload):
    code: str = Field(min_length=1, max_length=50)


class SubmissionInput(Payload):
    executionToken: str | None = Field(default=None, max_length=10000000)
    userId: int | None = None
    questionId: int = Field(gt=0)
    query: str = Field(min_length=1, max_length=20000)


class DatabaseQuery(Payload):
    query: str = Field(min_length=1, max_length=100000)


class DatabaseCreate(DatabaseInput):
    ddl: str = Field(default="", max_length=100000)
    seed: str = Field(default="", max_length=100000)


class UseQuestionInput(Payload):
    roomId: int = Field(gt=0)
