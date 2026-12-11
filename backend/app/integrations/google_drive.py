"""Tải slide PDF từ Google Drive / Google Slides / Google Docs và lưu cache trên đĩa.

File phải được chia sẻ "Bất kỳ ai có đường liên kết". Backend tải hộ trình duyệt nên không phụ
thuộc tài khoản Google đang đăng nhập. Dùng chung cho trang xem slide và AI đọc nội dung slide.
"""

import re
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi import HTTPException

from app.core.paths import STORAGE_DIR

FILE_ID = re.compile(r"^[\w-]{10,200}$")
SOURCES = {
    # File PDF/PPTX tải lên Drive
    "file": "https://drive.usercontent.google.com/download?id={id}&export=download&confirm=t",
    # Google Slides / Google Docs: Google tự xuất ra PDF
    "slides": "https://docs.google.com/presentation/d/{id}/export/pdf",
    "document": "https://docs.google.com/document/d/{id}/export?format=pdf",
}

DriveSource = tuple[str, str, str | None]  # (kind, file_id, resourcekey)


def parse_drive_url(url: str) -> DriveSource | None:
    """Link Google Drive / Slides / Docs -> (kind, file_id, resourcekey). Không phải Drive -> None.

    Cùng quy tắc với driveSource() ở frontend (features/review/pdf.ts).
    """
    try:
        u = urlparse(url.strip())
    except ValueError:
        return None
    key = (parse_qs(u.query).get("resourcekey") or [None])[0]
    if u.hostname == "drive.google.com":
        found = re.search(r"/file/d/([\w-]+)", u.path)
        file_id = found.group(1) if found else (parse_qs(u.query).get("id") or [None])[0]
        return ("file", file_id, key) if file_id else None
    if u.hostname == "docs.google.com" and "/d/e/" not in u.path:
        for kind, pattern in (
            ("slides", r"/presentation/d/([\w-]+)"),
            ("document", r"/document/d/([\w-]+)"),
        ):
            found = re.search(pattern, u.path)
            if found:
                return kind, found.group(1), key
    return None


class DrivePdfCache:
    """PDF đã tải từ Drive, giữ trên đĩa `ttl_seconds` giây rồi tải lại."""

    def __init__(
        self, cache_dir: Path, *, ttl_seconds: int = 3600, max_bytes: int = 80 * 1024 * 1024
    ) -> None:
        self.cache_dir = cache_dir
        self.ttl_seconds = ttl_seconds
        self.max_bytes = max_bytes

    def download(self, kind: str, file_id: str, resource_key: str | None) -> bytes:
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
        if len(data) > self.max_bytes:
            raise HTTPException(413, "File slide trên Drive quá lớn (tối đa 80 MB).")
        return data

    def path(self, kind: str, file_id: str, resource_key: str | None) -> Path:
        """Đường dẫn file PDF đã tải về (tải lại khi cache quá hạn)."""
        if kind not in SOURCES or not FILE_ID.match(file_id):
            raise HTTPException(404, "Link Google Drive không hợp lệ.")
        path = self.cache_dir / f"{kind}-{file_id}.pdf"
        fresh = path.is_file() and time.time() - path.stat().st_mtime < self.ttl_seconds
        if not fresh:
            data = self.download(kind, file_id, resource_key)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".tmp")
            temp.write_bytes(data)
            temp.replace(path)
        return path


pdf_cache = DrivePdfCache(STORAGE_DIR / "drive_cache")
