"""DB mẫu đã đăng ký trong CSDL quản lý."""

from sqlalchemy import text

from app.core.database import rows
from app.modules.workspace.repository.common import DATABASES


def databases(db):
    return rows(db, DATABASES + " ORDER BY d.database_id")


def database(db, database_id, *, lock=False):
    records = rows(
        db,
        "SELECT * FROM practice_databases WHERE database_id=:id"
        + (" FOR NO KEY UPDATE" if lock else ""),
        id=database_id,
    )
    return records[0] if records else None


def create_database(db, name, note, created_by=None):
    return db.execute(
        text(
            "INSERT INTO practice_databases(database_name,note,created_by) "
            "VALUES (:name,:note,:creator) RETURNING database_id"
        ),
        {"name": name, "note": note, "creator": created_by},
    ).scalar_one()


def update_database_note(db, database_id, note):
    db.execute(
        text("UPDATE practice_databases SET note=:note WHERE database_id=:id"),
        {"id": database_id, "note": note},
    )


def database_usage(db):
    return rows(
        db, "SELECT room_id,title,database_id FROM practice_rooms WHERE database_id IS NOT NULL"
    )


def has_running_exam(db, database_id):
    """Có sinh viên đang làm phòng thi (còn hạn) dùng DB mẫu này."""
    return bool(
        rows(
            db,
            """SELECT 1 FROM practice_rooms r JOIN practice_attempts a USING(room_id)
        WHERE r.database_id=:id AND r.duration>0 AND a.status='in_progress'
        AND r.end_time>LOCALTIMESTAMP
        AND a.start_at+r.duration*INTERVAL '1 minute'>LOCALTIMESTAMP LIMIT 1""",
            id=database_id,
        )
    )
