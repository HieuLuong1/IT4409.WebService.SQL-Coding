"""DB mẫu (template) trên sandbox: đăng ký, chạy SQL quản lý, xem trước."""

from fastapi import HTTPException

from app.modules.workspace.questions.content import unpack
from app.modules.workspace.repository import databases as database_repo
from app.modules.workspace.repository import definitions as definition_repo
from app.modules.workspace.services.common import (
    database_creator,
    database_record,
    owned_database,
)
from app.sandbox import runner


def databases(db, actor_id=None):
    usage = database_repo.database_usage(db)
    return [
        dict(
            id=str(d["database_id"]),
            databaseName=d["database_name"],
            note=unpack(d["note"], "database.v1")[0],
            **database_creator(d, actor_id),
            usedBy=[
                dict(id=str(r["room_id"]), name=r["title"])
                for r in usage
                if r["database_id"] == d["database_id"]
            ],
        )
        for d in database_repo.databases(db)
    ]


def preview(db, data):
    if data.databaseId is not None:
        template = database_record(db, data.databaseId)
        return runner.preview(template["database_name"], data.query)
    return runner.run("public", data.ddl, data.seed, data.query)


def run_database(db, database_id, query, actor_id=None):
    template = owned_database(db, database_id, actor_id)
    definition_repo.lock_definition(db, database_id)
    if database_repo.has_running_exam(db, database_id):
        raise HTTPException(
            409,
            "DB mẫu đang dùng trong phòng thi có sinh viên làm bài. "
            "Chỉ xem dữ liệu; hãy chờ kết thúc thi để chạy SQL quản lý.",
        )
    result = runner.run_template(template["database_name"], query)
    db.commit()
    return result


def initialize_database(db, database_id, query, actor_id=None):
    template = owned_database(db, database_id, actor_id)
    definition_repo.lock_definition(db, database_id)
    runner.create_template(template["database_name"], query)
    db.commit()
    return {"message": "Đã chuẩn bị DB mẫu trên Docker."}


def create_database(db, data, created_by=None):
    if any(d["database_name"] == data.databaseName for d in database_repo.databases(db)):
        raise HTTPException(
            409, "Tên database đã được đăng ký. Hãy mở DB có sẵn để chuẩn bị dữ liệu."
        )
    runner.create_template(data.databaseName, data.ddl, data.seed)
    try:
        database_id = database_repo.create_database(db, data.databaseName, data.note, created_by)
        result = next(d for d in databases(db, created_by) if d["id"] == str(database_id))
        db.commit()
        return result
    except BaseException:
        db.rollback()
        with runner.operation(data.databaseName) as admin:
            runner.drop(admin, data.databaseName)
        raise


def update_database(db, database_id, data, *, actor_id=None):
    old = owned_database(db, database_id, actor_id)
    if old["database_name"] != data.databaseName:
        raise HTTPException(
            400, "Không đổi tên DB mẫu đã tạo. Hãy tạo DB mới để tránh mất liên kết sử dụng."
        )
    database_repo.update_database_note(db, database_id, data.note)
    db.commit()
    return next(d for d in databases(db, actor_id) if d["id"] == str(database_id))
