"""Durable execution snapshots outside the group's database schema."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

from fastapi import HTTPException

from app.core.paths import STORAGE_DIR
from app.modules.workspace.repository.common import scope

STORAGE_ROOT = STORAGE_DIR / "executions"


def database_scope(db):
    identity = db.get_bind().engine.url.render_as_string(hide_password=True) + scope(db)
    return hashlib.sha256(identity.encode()).hexdigest()


def archive_path(scope, submission):
    # The timestamp prevents reusing another snapshot if a test DB is reset and IDs repeat.
    identity = f"{submission['submission_id']}:{submission['submitted_at'].isoformat()}"
    key = hashlib.sha256(identity.encode()).hexdigest()
    return STORAGE_ROOT / scope / f"{key}.json"


def save(scope, submission, result, error):
    path = archive_path(scope, submission)
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump({"result": result, "error": error}, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except (OSError, TypeError, ValueError) as exc:
        if temporary:
            temporary.unlink(missing_ok=True)
        raise HTTPException(503, "Chưa lưu được kết quả chạy. Bài nộp chưa được ghi nhận.") from exc
    return path


def load(scope, submission):
    path = archive_path(scope, submission)
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
        return stored if isinstance(stored, dict) else {}
    except (OSError, ValueError):
        return {}
