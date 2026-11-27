"""Backend tự tải slide PDF từ Google Drive / Google Slides rồi trả cho web.

Trình duyệt không nhúng trực tiếp Drive nữa nên không phụ thuộc tài khoản Google đang đăng nhập
(tài khoản trường, nhiều tài khoản, chặn cookie bên thứ ba...). File phải được chia sẻ
"Bất kỳ ai có đường liên kết". PDF được lưu tạm 1 giờ trong backend/storage/drive_cache/.
"""

import re
import time
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter()

FILE_ID = re.compile(r"^[\w-]{10,200}$")
CACHE_DIR = Path(__file__).resolve().parents[3] / "storage" / "drive_cache"
CACHE_SECONDS = 3600
MAX_BYTES = 80 * 1024 * 1024
SOURCES = {
    # File PDF/PPTX tải lên Drive
    "file": "https://drive.usercontent.google.com/download?id={id}&export=download&confirm=t",
    # Google Slides / Google Docs: Google tự xuất ra PDF
    "slides": "https://docs.google.com/presentation/d/{id}/export/pdf",
    "document": "https://docs.google.com/document/d/{id}/export?format=pdf",
}


def download(kind: str, file_id: str, resource_key: str | None) -> bytes:
    url = SOURCES[kind].format(id=file_id)
    params = {"resourcekey": resource_key} if resource_key else None
    try:
        response = httpx.get(url, params=params, follow_redirects=True, timeout=60)
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Backend không kết nối được Google Drive.") from exc
    data = response.content
    if response.status_code != 200 or not data.startswith(b"%PDF"):
        raise HTTPException(
            404,
            "Không tải được slide từ Google Drive: file chưa chia sẻ "
            "'Bất kỳ ai có đường liên kết' hoặc không phải file PDF.",
        )
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File slide trên Drive quá lớn (tối đa 80 MB).")
    return data


@router.get("/drive/{kind}/{file_id}.pdf", include_in_schema=False)
def drive_pdf(kind: str, file_id: str, resourcekey: str | None = None):
    """PDF của slide lưu trên Google Drive (kind: file | slides | document)."""
    if kind not in SOURCES or not FILE_ID.match(file_id):
        raise HTTPException(404, "Link Google Drive không hợp lệ.")
    path = CACHE_DIR / f"{kind}-{file_id}.pdf"
    fresh = path.is_file() and time.time() - path.stat().st_mtime < CACHE_SECONDS
    if not fresh:
        data = download(kind, file_id, resourcekey)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_bytes(data)
        temp.replace(path)
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={"Cache-Control": "public, max-age=3600"},
        content_disposition_type="inline",
    )
