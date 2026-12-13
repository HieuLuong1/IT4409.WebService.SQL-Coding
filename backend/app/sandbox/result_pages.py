"""Stored query rows: paginate captured output without executing SQL again."""

import json
import os
import re
import tempfile
from uuid import uuid4

from fastapi import HTTPException

from app.core.paths import STORAGE_DIR

ROOT = STORAGE_DIR / "query-results"


def _path(key):
    if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{32}", key):
        raise HTTPException(404, "Không tìm thấy dữ liệu kết quả.")
    return ROOT / f"{key}.json"


def _write(path, payload):
    temporary = None
    try:
        ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROOT, delete=False) as f:
            temporary = f.name
            json.dump(payload, f, ensure_ascii=False, default=str)
        os.replace(temporary, path)
    except (OSError, TypeError, ValueError) as exc:
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:
                pass
        raise HTTPException(503, "Chưa lưu được dữ liệu phân trang kết quả.") from exc


def _read(key):
    try:
        return json.loads(_path(key).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(404, "Không còn dữ liệu phân trang trên máy chủ này.") from exc


def save(rows):
    key = uuid4().hex
    _write(_path(key), {"owner": None, "rows": rows})
    return key


def assign_student(result, user_id):
    key = result.get("rowDataId")
    if key:
        payload = _read(key)
        payload["owner"] = user_id
        _write(_path(key), payload)


def page(key, user, offset, limit):
    payload = _read(key)
    if str(user.role) == "student" and payload.get("owner") != user.user_id:
        raise HTTPException(403, "Không có quyền xem kết quả này.")
    rows = payload["rows"]
    return {"rows": rows[offset : offset + limit], "rowCount": len(rows), "offset": offset}
