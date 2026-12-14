from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DatabaseInput(Payload):
    id: int | None = None
    databaseName: str = Field(min_length=1, max_length=63, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    note: str = Field(default="", max_length=5000)


class QuestionInput(Payload):
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    id: int | None = None
    content: str = Field(min_length=1, max_length=20000)
    referenceSql: str = Field(default="", max_length=20000)
    expectedResult: JsonValue = None
    points: Decimal = Field(default=0, ge=0, le=999.99, decimal_places=2)
    order: int = Field(ge=1)
    unlock: bool = False
    isRequired: bool = False  # Legacy metadata, no longer auto-selects questions.
    prerequisiteIds: list[int] = Field(default_factory=list, max_length=200)
    dependenciesConfirmed: bool = False
    previewToken: str | None = Field(default=None, max_length=10000000)

    @model_validator(mode="after")
    def validate_dependencies(self):
        if any(i <= 0 for i in self.prerequisiteIds) or len(set(self.prerequisiteIds)) != len(
            self.prerequisiteIds
        ):
            raise ValueError("Danh sách câu tiên quyết không hợp lệ hoặc bị trùng.")
        return self


class QuestionAvailability(Payload):
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    unlock: bool


class BankQuestionCreate(QuestionInput):
    databaseId: int = Field(gt=0)


class BankQuestionPreview(Payload):
    isRequired: bool = False  # Accepted for old clients; not used to infer dependencies.
    prerequisiteIds: list[int] = Field(default_factory=list, max_length=200)
    dependenciesConfirmed: bool = False
    databaseId: int = Field(gt=0)
    query: str = Field(min_length=1, max_length=20000)
    order: int = Field(ge=1)
    questionId: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_dependencies(self):
        if any(i <= 0 for i in self.prerequisiteIds) or len(set(self.prerequisiteIds)) != len(
            self.prerequisiteIds
        ):
            raise ValueError("Danh sách câu tiên quyết không hợp lệ hoặc bị trùng.")
        return self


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
    questionIds: list[int] | None = Field(default=None, max_length=200)
    questionRevisions: dict[str, str] | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def validate_relations(self):
        if self.questionIds is not None:
            if any(q <= 0 for q in self.questionIds) or len(set(self.questionIds)) != len(
                self.questionIds
            ):
                raise ValueError("Danh sách câu hỏi có ID không hợp lệ hoặc bị trùng.")
        if self.questionRevisions is not None:
            if self.questionIds is None or set(self.questionRevisions) != set(
                map(str, self.questionIds)
            ):
                raise ValueError("Phiên bản phải khớp với danh sách câu hỏi đã chọn.")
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


class FinishDraftsInput(Payload):
    userId: int | None = Field(default=None, gt=0)
    answers: list[SubmissionInput] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def unique_questions(self):
        ids = [answer.questionId for answer in self.answers]
        if len(ids) != len(set(ids)):
            raise ValueError("Mỗi câu chỉ được gửi một bản nháp.")
        return self


class DatabaseQuery(Payload):
    query: str = Field(min_length=1, max_length=100000)


class DatabaseCreate(DatabaseInput):
    ddl: str = Field(default="", max_length=100000)
    seed: str = Field(default="", max_length=100000)


class UseQuestionInput(Payload):
    roomId: int = Field(gt=0)
