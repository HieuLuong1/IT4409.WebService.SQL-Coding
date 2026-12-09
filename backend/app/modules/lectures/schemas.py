from pydantic import BaseModel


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
