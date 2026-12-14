from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.transactions import TransactionGuard
from app.modules.auth.dependencies import CurrentUser, StudentUser, TeacherUser
from app.modules.users.models import Role
from app.modules.workspace import analytics
from app.modules.workspace.realtime import publish_change
from app.modules.workspace.schemas import (
    BankQuestionCreate,
    BankQuestionPreview,
    DatabaseCreate,
    DatabaseInput,
    DatabaseQuery,
    JoinByCodeInput,
    JoinInput,
    PreviewInput,
    QuestionAvailability,
    QuestionInput,
    RoomInput,
    SubmissionInput,
    FinishDraftsInput,
    UseQuestionInput,
)
from app.modules.workspace.services import attempts as attempt_service
from app.modules.workspace.services import bank as bank_service
from app.modules.workspace.services import common as access_service
from app.modules.workspace.services import databases as database_service
from app.modules.workspace.services import rooms as room_service
from app.sandbox import catalog, result_pages

router = APIRouter()
Db = Annotated[Session, Depends(get_db)]


execute = TransactionGuard(
    "Không truy cập được database quản lý.",
    conflict_message="Mã phòng bị trùng hoặc dữ liệu tham chiếu không hợp lệ.",
)


def effective_user(user, requested):
    if user.role == Role.STUDENT:
        if requested is not None and requested != user.user_id:
            raise HTTPException(403, "Không được sử dụng lượt làm của sinh viên khác.")
        return user.user_id
    if requested is None:
        raise HTTPException(400, "Hãy chọn sinh viên để thử luồng.")
    return requested


@router.get("/rooms")
def list_rooms(db: Db, user: CurrentUser, summary: bool = False):
    return execute(db, lambda: room_service.list_rooms(db, user=user, summary=summary))


@router.get("/rooms-page")
def room_page(
    db: Db, user: CurrentUser,
    page: int = Query(1, ge=1), page_size: int = Query(6, ge=1, le=6),
    search: str = Query("", max_length=200),
    mode: Literal["exam", "practice"] | None = None,
    status: Literal["open", "paused", "closed"] | None = None,
    visibility: Literal["public", "private"] | None = None,
):
    return execute(db, lambda: room_service.room_page(
        db, user, page=page, page_size=page_size, search=search,
        mode=mode, status=status, visibility=visibility,
    ))


@router.get("/rooms/{room_id}")
def get_room(
    room_id: int,
    db: Db,
    user: CurrentUser,
    study: bool = False,
    include_submissions: bool = True,
):
    return execute(
        db,
        lambda: room_service.get_room(
            db, room_id, user, study=study, include_submissions=include_submissions
        ),
    )


@router.post("/rooms", status_code=201)
def create_room(data: RoomInput, db: Db, user: TeacherUser, background_tasks: BackgroundTasks):
    room = execute(db, lambda: room_service.save_room(db, data))
    background_tasks.add_task(publish_change, "room_created", int(room["id"]))
    return room


@router.put("/rooms/{room_id}")
def update_room(
    room_id: int, data: RoomInput, db: Db, user: TeacherUser, background_tasks: BackgroundTasks
):
    room = execute(db, lambda: room_service.save_room(db, data, room_id))
    background_tasks.add_task(publish_change, "room_updated", room_id)
    return room


@router.post("/rooms/{room_id}/exam-definition/confirm")
def confirm_exam_definition(
    room_id: int, db: Db, user: TeacherUser, background_tasks: BackgroundTasks
):
    result = execute(db, lambda: room_service.confirm_exam_definition(db, room_id))
    background_tasks.add_task(publish_change, "room_updated", room_id)
    return result


@router.delete("/rooms/{room_id}")
def delete_room(room_id: int, db: Db, user: TeacherUser, background_tasks: BackgroundTasks):
    execute(db, lambda: room_service.delete_room(db, room_id))
    background_tasks.add_task(publish_change, "room_deleted", room_id)
    return {"message": "Đã xóa phòng."}


@router.get("/students")
def students(db: Db, user: TeacherUser):
    return execute(db, lambda: room_service.students(db))


@router.get("/databases")
def databases(db: Db, user: CurrentUser):
    return execute(
        db,
        lambda: database_service.databases(
            db, user.user_id if user.role in (Role.TEACHER, Role.ADMIN) else None
        ),
    )


@router.get("/databases/{database_id}/inspect")
def inspect_database(database_id: int, db: Db, user: TeacherUser):
    template = execute(db, lambda: access_service.database_record(db, database_id))
    return catalog.inspect(template["database_name"])


@router.get("/databases/{database_id}/data")
def database_data(
    database_id: int,
    db: Db,
    user: TeacherUser,
    schema: str = Query(default="public", min_length=1, max_length=63),
    table: str = Query(min_length=1, max_length=63),
    offset: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=20, ge=1, le=100),
):
    template = execute(db, lambda: access_service.database_record(db, database_id))
    return catalog.data_page(template["database_name"], schema, table, offset, limit)


@router.post("/databases/{database_id}/run")
def run_database(database_id: int, data: DatabaseQuery, db: Db, user: TeacherUser):
    return execute(
        db, lambda: database_service.run_database(db, database_id, data.query, user.user_id)
    )


@router.post("/databases/{database_id}/initialize")
def initialize(database_id: int, data: DatabaseQuery, db: Db, user: TeacherUser):
    return execute(
        db, lambda: database_service.initialize_database(db, database_id, data.query, user.user_id)
    )


@router.post("/rooms/{room_id}/attempts", status_code=201)
def join(
    room_id: int, data: JoinInput, db: Db, user: CurrentUser, background_tasks: BackgroundTasks
):
    data = data.model_copy(update={"userId": effective_user(user, data.userId)})
    attempt = execute(db, lambda: attempt_service.join_room(db, room_id, data))
    if not attempt.get("resumed"):
        background_tasks.add_task(
            publish_change, "attempt_started", room_id, attempt, int(attempt["userId"])
        )
    return attempt


@router.get("/attempts/{attempt_id}/submissions")
def attempt_submissions(attempt_id: int, db: Db, user: CurrentUser, user_id: int | None = None):
    return execute(
        db, lambda: room_service.attempt_submissions(db, attempt_id, effective_user(user, user_id))
    )


@router.post("/attempts/{attempt_id}/submissions", status_code=201)
def submit(
    attempt_id: int,
    data: SubmissionInput,
    db: Db,
    user: CurrentUser,
    background_tasks: BackgroundTasks,
):
    data = data.model_copy(update={"userId": effective_user(user, data.userId)})
    result = execute(db, lambda: attempt_service.submit(db, attempt_id, data))
    background_tasks.add_task(
        publish_change,
        "submission_created",
        int(result["roomId"]),
        {"submissionId": result["id"], "attemptId": str(attempt_id)},
        int(result["userId"]),
    )
    return result


@router.post("/attempts/{attempt_id}/submit-answer", status_code=201)
def submit_answer(
    attempt_id: int, data: SubmissionInput, db: Db, user: CurrentUser,
    background_tasks: BackgroundTasks,
):
    data = data.model_copy(update={"userId": effective_user(user, data.userId)})
    result = execute(db, lambda: attempt_service.submit(db, attempt_id, data, run_if_missing=True))
    background_tasks.add_task(
        publish_change, "submission_created", int(result["roomId"]),
        {"submissionId": result["id"], "attemptId": str(attempt_id)}, int(result["userId"]),
    )
    return result


@router.post("/attempts/{attempt_id}/finish-with-drafts")
def finish_with_drafts(
    attempt_id: int, data: FinishDraftsInput, db: Db, user: CurrentUser,
    background_tasks: BackgroundTasks,
):
    data = data.model_copy(update={"userId": effective_user(user, data.userId)})
    result = execute(db, lambda: attempt_service.finish_with_drafts(
        db, attempt_id, data, background_tasks=background_tasks,
    ))
    background_tasks.add_task(
        publish_change, "attempt_finished", int(result["roomId"]), result, int(result["userId"]),
    )
    return result


@router.post("/sandbox/preview")
def preview(data: PreviewInput, db: Db, user: TeacherUser):
    return execute(db, lambda: database_service.preview(db, data))


@router.post("/attempts/{attempt_id}/run")
def run_attempt(attempt_id: int, data: SubmissionInput, db: Db, user: CurrentUser):
    data = data.model_copy(update={"userId": effective_user(user, data.userId)})
    return execute(db, lambda: attempt_service.run_attempt(db, attempt_id, data))


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: int, db: Db, user: CurrentUser, user_id: int | None = None):
    return execute(
        db, lambda: attempt_service.get_attempt(db, attempt_id, effective_user(user, user_id))
    )


@router.post("/attempts/{attempt_id}/definition/confirm")
def confirm_practice_definition(
    attempt_id: int, db: Db, user: TeacherUser, background_tasks: BackgroundTasks
):
    result = execute(db, lambda: attempt_service.confirm_practice_definition(db, attempt_id))
    background_tasks.add_task(publish_change, "room_updated", int(result["roomId"]))
    return result


@router.get("/attempts/{attempt_id}/sample-data")
def attempt_sample_data(
    attempt_id: int,
    db: Db,
    user: CurrentUser,
    response: Response,
    user_id: int | None = None,
    schema: str = Query(default="public", min_length=1, max_length=63),
    table: str | None = Query(default=None, min_length=1, max_length=63),
    offset: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=20, ge=1, le=100),
    include_data: bool = True,
):
    response.headers["Cache-Control"] = "no-store"
    return execute(
        db,
        lambda: attempt_service.attempt_sample_data(
            db,
            attempt_id,
            effective_user(user, user_id),
            schema,
            table,
            offset,
            limit,
            include_data=include_data,
        ),
    )


@router.post("/attempts/{attempt_id}/finish")
def finish(
    attempt_id: int, data: JoinInput, db: Db, user: CurrentUser, background_tasks: BackgroundTasks
):
    result = execute(
        db,
        lambda: attempt_service.finish_attempt(
            db, attempt_id, effective_user(user, data.userId), background_tasks=background_tasks
        ),
    )
    background_tasks.add_task(
        publish_change, "attempt_finished", int(result["roomId"]), result, int(result["userId"])
    )
    return result


@router.post("/databases", status_code=201)
def create_database(data: DatabaseCreate, db: Db, user: TeacherUser):
    return execute(db, lambda: database_service.create_database(db, data, user.user_id))


@router.get("/questions")
def bank_questions(
    db: Db,
    user: TeacherUser,
    databaseId: int | None = Query(default=None, gt=0),
    summary: bool = False,
):
    return execute(
        db, lambda: bank_service.bank_questions(db, user.user_id, databaseId, summary=summary)
    )


@router.post("/questions", status_code=201)
def create_question(
    data: BankQuestionCreate, db: Db, user: TeacherUser, background_tasks: BackgroundTasks
):
    result = execute(db, lambda: bank_service.save_bank_question(db, data, actor_id=user.user_id))
    for room_id in execute(db, lambda: bank_service.question_room_ids(db, int(result["id"]))):
        background_tasks.add_task(publish_change, "room_updated", room_id)
    return result


@router.post("/questions/preview")
def preview_bank_question(data: BankQuestionPreview, db: Db, user: TeacherUser):
    return execute(
        db,
        lambda: bank_service.preview_bank_question(
            db,
            data.databaseId,
            data.query,
            data.order,
            data.questionId,
            prerequisite_ids=data.prerequisiteIds,
            dependencies_confirmed=data.dependenciesConfirmed,
            actor_id=user.user_id,
        ),
    )


@router.put("/questions/{question_id}")
def update_question(
    question_id: int,
    data: QuestionInput,
    db: Db,
    user: TeacherUser,
    background_tasks: BackgroundTasks,
):
    result = execute(
        db, lambda: bank_service.save_bank_question(db, data, question_id, actor_id=user.user_id)
    )
    for room_id in execute(db, lambda: bank_service.question_room_ids(db, question_id)):
        background_tasks.add_task(publish_change, "room_updated", room_id)
    return result


@router.put("/questions/{question_id}/availability")
def set_question_availability(
    question_id: int,
    data: QuestionAvailability,
    db: Db,
    user: TeacherUser,
    background_tasks: BackgroundTasks,
):
    result = execute(
        db,
        lambda: bank_service.set_question_availability(
            db, question_id, data.unlock, data.revision, actor_id=user.user_id
        ),
    )
    for room_id in execute(db, lambda: bank_service.question_room_ids(db, question_id)):
        background_tasks.add_task(publish_change, "room_updated", room_id)
    return result


@router.delete("/questions/{question_id}")
def delete_question(question_id: int, db: Db, user: TeacherUser, background_tasks: BackgroundTasks):
    room_ids = execute(db, lambda: bank_service.question_room_ids(db, question_id))
    execute(db, lambda: bank_service.delete_bank_question(db, question_id, actor_id=user.user_id))
    for room_id in room_ids:
        background_tasks.add_task(publish_change, "room_updated", room_id)
    return {"message": "Đã khóa câu hỏi. Câu hỏi và bài làm cũ vẫn được giữ nguyên."}


@router.put("/databases/{database_id}")
def update_database(database_id: int, data: DatabaseInput, db: Db, user: TeacherUser):
    return execute(
        db, lambda: database_service.update_database(db, database_id, data, actor_id=user.user_id)
    )


@router.post("/questions/{question_id}/use")
def use_question(
    question_id: int,
    data: UseQuestionInput,
    db: Db,
    user: TeacherUser,
    background_tasks: BackgroundTasks,
):
    result = execute(db, lambda: room_service.copy_question(db, question_id, data.roomId))
    background_tasks.add_task(publish_change, "room_updated", data.roomId)
    return result


@router.post("/questions/{question_id}/preview")
def preview_question(question_id: int, data: DatabaseQuery, db: Db, user: TeacherUser):
    return execute(db, lambda: bank_service.preview_question(db, question_id, data.query))


@router.post("/join")
def join_by_code(
    data: JoinByCodeInput, db: Db, user: StudentUser, background_tasks: BackgroundTasks
):
    result = execute(db, lambda: attempt_service.join_by_code(db, data.code, user.user_id))
    if not result.get("resumed"):
        background_tasks.add_task(
            publish_change, "attempt_started", int(result["roomId"]), result, user.user_id
        )
    return result


@router.get("/analytics")
def statistics(
    db: Db,
    user: TeacherUser,
    room_id: int | None = Query(default=None, gt=0),
    page: int = Query(default=1, ge=1, le=1000000),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str = Query(default="", max_length=200),
    filter: str = Query(
        default="all", pattern="^(all|in_progress|submitted|expired|graded|awaiting)$"
    ),
):
    return execute(db, lambda: analytics.statistics(db, room_id, page, page_size, search, filter))


@router.get("/activities")
def activities(
    db: Db,
    user: TeacherUser,
    room_id: int | None = Query(default=None, gt=0),
    page: int = Query(default=1, ge=1, le=1000000),
    page_size: int = Query(default=25, ge=1, le=100),
):
    return execute(db, lambda: analytics.activities(db, room_id, page, page_size))


@router.get("/result-rows/{key}")
def result_rows(
    key: str,
    user: CurrentUser,
    offset: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=10, ge=1, le=100),
):
    return result_pages.page(key, user, offset, limit)
