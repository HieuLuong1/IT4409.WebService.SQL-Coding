from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator


class ChapterSummary(BaseModel):
    id: int
    title: str
    order: int
    slideCount: int
    questionCount: int
    firstSlideId: int | None = None  # bấm vào chương là mở thẳng slide này


class LectureOut(BaseModel):
    id: int
    title: str
    description: str
    chapters: list[ChapterSummary]


class SlideSummary(BaseModel):
    id: int
    title: str
    url: str


class ChapterDetail(BaseModel):
    id: int
    title: str
    order: int
    lectureId: int
    lectureTitle: str
    slides: list[SlideSummary]


class QuizOption(BaseModel):
    key: str
    text: str


class TheoryQuestion(BaseModel):
    id: int
    content: str
    options: list[QuizOption]
    correctOption: str
    source: str | None = None
    slideCheckpoint: int | None = None


class SlideDetail(BaseModel):
    id: int
    title: str
    url: str
    chapterId: int
    chapterTitle: str
    index: int  # vị trí slide trong chương, bắt đầu từ 1
    total: int
    prevSlideId: int | None
    nextSlideId: int | None
    questions: list[TheoryQuestion]  # câu hỏi checkpoint của slide này
    fallbackQuestions: list[TheoryQuestion]  # câu khác của chương, dùng khi trả lời sai


class QuizChapter(BaseModel):
    id: int
    title: str
    lectureTitle: str


class ChapterQuiz(BaseModel):
    chapter: QuizChapter
    questions: list[TheoryQuestion]
    # Đề AI: backend tạo sẵn phiên ôn tập (để đếm lượt/ngày), web không cần gọi /revision-sessions
    sessionId: int | None = None


# ---------- Giáo viên quản lý bài giảng (dữ liệu vào) ----------

ANSWER_KEYS = ("A", "B", "C", "D")
BANK_STATUSES = ("active", "hidden")


def _line(value: str) -> str:
    """Tiêu đề: gộp khoảng trắng thừa, không được để trống."""
    value = " ".join(value.split())
    if not value:
        raise ValueError("Không được để trống.")
    return value


def _block(value: str) -> str:
    """Nội dung nhiều dòng: chỉ bỏ khoảng trắng đầu/cuối."""
    value = value.strip()
    if not value:
        raise ValueError("Không được để trống.")
    return value


Title = Annotated[str, Field(min_length=1, max_length=255), AfterValidator(_line)]


class LectureIn(BaseModel):
    title: Title
    description: str = Field(default="", max_length=5000)


class ChapterIn(BaseModel):
    title: Title
    order: int | None = Field(default=None, ge=1, le=999)


class SlideIn(BaseModel):
    title: Title
    url: str = Field(min_length=1, max_length=2000)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith(("https://", "http://")):
            raise ValueError("Link slide phải bắt đầu bằng https://")
        return value


class QuestionIn(BaseModel):
    content: Annotated[str, Field(min_length=1, max_length=5000), AfterValidator(_block)]
    options: dict[str, str]
    correctOption: Literal["A", "B", "C", "D"]
    source: str = Field(default="", max_length=255)
    status: Literal["active", "hidden"] = "active"
    slideCheckpoint: int | None = Field(default=None, ge=1)

    @field_validator("options")
    @classmethod
    def _options(cls, value: dict[str, str]) -> dict[str, str]:
        cleaned = {k: " ".join(str(value.get(k) or "").split()) for k in ANSWER_KEYS}
        if not all(cleaned.values()):
            raise ValueError("Cần nhập đủ 4 đáp án A, B, C, D.")
        if len({v.lower() for v in cleaned.values()}) < 4:
            raise ValueError("4 đáp án không được trùng nhau.")
        if any(len(v) > 1000 for v in cleaned.values()):
            raise ValueError("Mỗi đáp án tối đa 1000 ký tự.")
        return cleaned


# ---------- Phiên ôn tập ----------

SessionState = Literal["finished", "in_progress", "abandoned"]


class SessionStart(BaseModel):
    chapterId: int
    questionIds: list[int] = Field(default_factory=list, max_length=100)


class SessionCreated(BaseModel):
    id: int


class SessionQuestion(BaseModel):
    id: int
    order: int | None
    content: str


class SessionLog(BaseModel):
    id: int
    userId: int
    username: str
    fullName: str | None
    chapterId: int
    chapterTitle: str
    lectureTitle: str | None
    questionCount: int
    questions: list[SessionQuestion]
    startedAt: datetime | None
    endedAt: datetime | None
    durationSeconds: int | None
    status: SessionState


class SessionPage(BaseModel):
    total: int
    items: list[SessionLog]


# ---------- Đề AI ----------


class AiStatus(BaseModel):
    enabled: bool
    model: str
    limit: int | None  # None = không giới hạn (giảng viên, admin)
    used: int
    remaining: int | None
