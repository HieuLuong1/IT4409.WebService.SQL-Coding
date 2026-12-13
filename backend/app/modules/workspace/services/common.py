"""Tra cứu phòng / DB mẫu, kiểm tra quyền và serialize dùng chung giữa các service."""

from fastapi import HTTPException

from app.modules.users.models import Role
from app.modules.workspace.repository import bank as bank_repo
from app.modules.workspace.repository import databases as database_repo
from app.modules.workspace.repository import rooms as room_repo

ROOM_CLOSED_MESSAGE = "Phòng đã đóng."


def room_record(db, room_id, lock=False, share=False):
    room = room_repo.room(db, room_id, lock, share)
    if not room:
        raise HTTPException(404, "Không tìm thấy phòng.")
    return room


def require_room_access(db, room_id, user, *, member_only=False):
    room = room_record(db, room_id)
    if user is not None and user.role == Role.STUDENT:
        if not room_repo.member(db, room_id, user.user_id) and (
            member_only or room["visibility"] != "public"
        ):
            raise HTTPException(403, "Hãy nhập mã phòng để tham gia trước.")
    return room


def serialize_question(q, teacher=False):
    return dict(
        id=str(q["question_id"]),
        content=q["content"],
        referenceSql=(q["reference_sql"] or "") if teacher else "",
        expectedResult=q["expected_result"] if teacher else None,
        points=q["points"],
        order=q.get("source_question_order") or q["question_order"],
        unlock=bool(q["unlock"]),
        isRequired=bool(q.get("is_required")),
        prerequisiteIds=list(map(str, q.get("prerequisite_ids") or [])),
        dependencyStatus=q.get("dependency_status") or "legacy",
    )


def database_creator(record, actor_id=None):
    return dict(
        createdBy=str(record["created_by"]) if record.get("created_by") is not None else None,
        creatorName=record.get("creator_name"),
        creatorUsername=record.get("creator_username"),
        canEdit=actor_id is not None and record.get("created_by") == actor_id,
    )


def database_record(db, database_id):
    record = database_repo.database(db, database_id)
    if not record:
        raise HTTPException(404, "Không tìm thấy database mẫu.")
    return record


def owned_database(db, database_id, actor_id):
    record = database_repo.database(db, database_id, lock=True)
    if not record:
        raise HTTPException(404, "Không tìm thấy database mẫu.")
    if actor_id is None or record["created_by"] is None or record["created_by"] != actor_id:
        raise HTTPException(
            403, "Chỉ người tạo database mới được chỉnh sửa database và ngân hàng câu hỏi."
        )
    return record


def owned_question_database(db, question_id, actor_id):
    found = bank_repo.question_database(db, question_id)
    if not found:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    if found["database_id"] is None:
        raise HTTPException(403, "Câu hỏi chưa có database và chủ sở hữu, không thể chỉnh sửa.")
    return owned_database(db, found["database_id"], actor_id)
