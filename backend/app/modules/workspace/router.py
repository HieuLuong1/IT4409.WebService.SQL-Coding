from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.workspace import service
from app.modules.workspace.realtime import publish_change
from app.modules.workspace.schemas import JoinInput, RoomInput, SubmissionInput

router = APIRouter()
Db = Annotated[Session, Depends(get_db)]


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
def list_rooms(db: Db):
    return execute(db, lambda: service.list_rooms(db))


@router.get("/rooms/{room_id}")
def get_room(room_id: int, db: Db):
    return execute(db, lambda: service.get_room(db, room_id))


@router.post("/rooms", status_code=201)
def create_room(data: RoomInput, db: Db, background_tasks: BackgroundTasks):
    room = execute(db, lambda: service.save_room(db, data))
    background_tasks.add_task(publish_change, "room_created", int(room["id"]))
    return room


@router.put("/rooms/{room_id}")
def update_room(room_id: int, data: RoomInput, db: Db, background_tasks: BackgroundTasks):
    room = execute(db, lambda: service.save_room(db, data, room_id))
    background_tasks.add_task(publish_change, "room_updated", room_id)
    return room


@router.delete("/rooms/{room_id}")
def delete_room(room_id: int, db: Db, background_tasks: BackgroundTasks):
    execute(db, lambda: service.delete_room(db, room_id))
    background_tasks.add_task(publish_change, "room_deleted", room_id)
    return {"message": "Đã xóa phòng."}


@router.get("/students")
def students(db: Db):
    return execute(db, lambda: service.students(db))


@router.post("/rooms/{room_id}/attempts", status_code=201)
def join(room_id: int, data: JoinInput, db: Db, background_tasks: BackgroundTasks):
    attempt = execute(db, lambda: service.join_room(db, room_id, data))
    background_tasks.add_task(publish_change, "attempt_started", room_id, attempt)
    return attempt


@router.post("/attempts/{attempt_id}/submissions", status_code=201)
def submit(attempt_id: int, data: SubmissionInput, db: Db, background_tasks: BackgroundTasks):
    submission = execute(db, lambda: service.submit(db, attempt_id, data))
    background_tasks.add_task(
        publish_change,
        "submission_created",
        int(submission["roomId"]),
        {
            "submissionId": submission["id"],
            "attemptId": str(attempt_id),
            "questionId": str(data.questionId),
            "userId": str(data.userId),
        },
    )
    return submission
