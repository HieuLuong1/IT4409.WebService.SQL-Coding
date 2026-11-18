from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser, StudentUser, TeacherUser
from app.modules.workspace import analytics, service
from app.modules.workspace.realtime import publish_change
from app.modules.workspace.schemas import (
    GradeInput,
    JoinByCodeInput,
    JoinInput,
    RoomInput,
    SubmissionInput,
)

router = APIRouter()
Db = Annotated[Session, Depends(get_db)]
Page = Annotated[int, Query(ge=1, le=1000000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
RoomFilter = Annotated[int | None, Query(ge=1)]


def execute(db: Session, action: Callable):
    try:
        return action()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Mã phòng bị trùng hoặc dữ liệu tham chiếu không hợp lệ.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            503, "Không truy cập được database. Kiểm tra PostgreSQL và .env."
        ) from exc


@router.get("/rooms")
def list_rooms(db: Db, user: CurrentUser):
    return execute(db, lambda: service.list_rooms(db, user))


@router.get("/rooms/{room_id}")
def get_room(room_id: int, db: Db, user: CurrentUser):
    return execute(db, lambda: service.get_room(db, room_id, user))


@router.post("/rooms", status_code=201)
def create_room(data: RoomInput, db: Db, user: TeacherUser, background_tasks: BackgroundTasks):
    room = execute(db, lambda: service.save_room(db, data, user))
    background_tasks.add_task(publish_change, "room_created", int(room["id"]))
    return room


@router.put("/rooms/{room_id}")
def update_room(
    room_id: int, data: RoomInput, db: Db, user: TeacherUser, background_tasks: BackgroundTasks
):
    room = execute(db, lambda: service.save_room(db, data, user, room_id))
    background_tasks.add_task(publish_change, "room_updated", room_id)
    return room


@router.delete("/rooms/{room_id}")
def delete_room(room_id: int, db: Db, user: TeacherUser, background_tasks: BackgroundTasks):
    execute(db, lambda: service.delete_room(db, room_id))
    background_tasks.add_task(publish_change, "room_deleted", room_id)
    return {"message": "Đã xóa phòng."}


@router.get("/students")
def students(db: Db, user: TeacherUser):
    return execute(db, lambda: service.students(db))


def announce_join(attempt, background_tasks):
    if not attempt["resumed"]:
        background_tasks.add_task(
            publish_change,
            "attempt_started",
            int(attempt["roomId"]),
            attempt,
            int(attempt["userId"]),
        )
    return attempt


@router.post("/join")
def join_by_code(
    data: JoinByCodeInput, db: Db, user: StudentUser, background_tasks: BackgroundTasks
):
    attempt = execute(db, lambda: service.join_by_code(db, data.code, user))
    return announce_join(attempt, background_tasks)


@router.post("/rooms/{room_id}/attempts")
def join(
    room_id: int, data: JoinInput, db: Db, user: StudentUser, background_tasks: BackgroundTasks
):
    attempt = execute(db, lambda: service.join_room(db, room_id, data, user))
    return announce_join(attempt, background_tasks)


@router.post("/attempts/{attempt_id}/submissions", status_code=201)
def submit(
    attempt_id: int,
    data: SubmissionInput,
    db: Db,
    user: StudentUser,
    background_tasks: BackgroundTasks,
):
    submission = execute(db, lambda: service.submit(db, attempt_id, data, user))
    background_tasks.add_task(
        publish_change,
        "submission_created",
        int(submission["roomId"]),
        {
            "submissionId": submission["id"],
            "attemptId": str(attempt_id),
            "questionId": str(data.questionId),
            "userId": str(user.user_id),
        },
        user.user_id,
    )
    return submission


@router.post("/attempts/{attempt_id}/finish")
def finish(attempt_id: int, db: Db, user: StudentUser, background_tasks: BackgroundTasks):
    attempt = execute(db, lambda: service.finish(db, attempt_id, user))
    background_tasks.add_task(
        publish_change, "attempt_finished", int(attempt["roomId"]), attempt, user.user_id
    )
    return attempt


@router.put("/submissions/{submission_id}/grade")
def grade(
    submission_id: int,
    data: GradeInput,
    db: Db,
    user: TeacherUser,
    background_tasks: BackgroundTasks,
):
    result = execute(db, lambda: service.grade(db, submission_id, data))
    background_tasks.add_task(
        publish_change, "submission_graded", int(result["roomId"]), result, int(result["userId"])
    )
    return result


@router.get("/analytics")
def statistics(
    db: Db, user: TeacherUser, room_id: RoomFilter = None, page: Page = 1, page_size: PageSize = 25
):
    return execute(db, lambda: analytics.statistics(db, room_id, page, page_size))


@router.get("/activities")
def activities(
    db: Db, user: TeacherUser, room_id: RoomFilter = None, page: Page = 1, page_size: PageSize = 25
):
    return execute(db, lambda: analytics.activities(db, room_id, page, page_size))
