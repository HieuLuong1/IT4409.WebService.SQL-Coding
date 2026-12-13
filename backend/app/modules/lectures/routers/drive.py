"""Backend tự tải slide PDF từ Google Drive / Google Slides rồi trả cho web.

Trình duyệt không nhúng trực tiếp Drive nữa nên không phụ thuộc tài khoản Google đang đăng nhập
(tài khoản trường, nhiều tài khoản, chặn cookie bên thứ ba...). File phải được chia sẻ
"Bất kỳ ai có đường liên kết". PDF được lưu tạm 1 giờ trong backend/storage/drive_cache/
(xem app/integrations/google_drive.py).
"""

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.integrations.google_drive import pdf_cache

router = APIRouter()


@router.get("/drive/{kind}/{file_id}.pdf", include_in_schema=False)
def drive_pdf(kind: str, file_id: str, resourcekey: str | None = None):
    """PDF của slide lưu trên Google Drive (kind: file | slides | document)."""
    return FileResponse(
        pdf_cache.path(kind, file_id, resourcekey),
        media_type="application/pdf",
        headers={"Cache-Control": "public, max-age=3600"},
        content_disposition_type="inline",
    )
