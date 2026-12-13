"""Client gọi Google Gemini (generateContent) trả về JSON theo schema (structured output)."""

import json
import time

import httpx
from fastapi import HTTPException

from app.core.config import settings

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRY_STATUS = {500, 502, 503, 504}  # lỗi tạm thời phía Google (quá tải) -> thử lại
RETRY_WAITS = (2, 5)  # giây chờ trước lần thử lại thứ 2, thứ 3
INVALID_FORMAT = "AI trả kết quả không đúng định dạng, thử lại."


def google_message(response: httpx.Response) -> str:
    """Lý do Google trả về (error.message) để hiện cho người dùng / người cài đặt."""
    try:
        message = str(response.json()["error"]["message"])
    except (ValueError, KeyError, TypeError):
        message = response.text
    return " ".join(message.split())[:200]


def response_text(response: httpx.Response) -> str:
    """Ghép phần chữ của câu trả lời (bỏ qua phần 'thought' của model có suy luận)."""
    parts = response.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


class GeminiClient:
    """Gửi prompt tới danh sách model (model chính trước, rồi các model dự phòng).

    Google quá tải (5xx) thì thử lại tối đa 3 lần rồi chuyển sang model dự phòng;
    model không tồn tại (404) hoặc hết lượt (429) thì chuyển luôn sang model dự phòng.
    """

    def __init__(self, api_key: str, models: list[str]) -> None:
        self.api_key = api_key
        self.models = models

    @classmethod
    def from_settings(cls) -> "GeminiClient":
        """Đọc cấu hình tại thời điểm gọi (GEMINI_MODEL + GEMINI_FALLBACK_MODELS)."""
        names = [settings.gemini_model, *settings.gemini_fallback_models.split(",")]
        models = list(dict.fromkeys(n.strip() for n in names if n.strip()))
        return cls(settings.gemini_api_key, models)

    def generate_json(self, prompt: str, schema: dict, *, temperature: float = 1.0):
        """Trả về JSON đã parse; lỗi phía Google được đổi thành HTTPException dễ hiểu."""
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "temperature": temperature,
            },
        }
        errors: list[str] = []
        last_status = 0
        for model in self.models:
            for attempt in range(len(RETRY_WAITS) + 1):
                if attempt:
                    time.sleep(RETRY_WAITS[attempt - 1])
                try:
                    response = httpx.post(
                        GEMINI_URL.format(model=model),
                        headers={"x-goog-api-key": self.api_key},
                        json=body,
                        timeout=120,
                    )
                except httpx.HTTPError:
                    last_status = 0
                    if attempt == len(RETRY_WAITS):
                        errors.append(f"{model}: không kết nối được")
                    continue
                if response.status_code == 200:
                    try:
                        return json.loads(response_text(response))
                    except (KeyError, IndexError, TypeError, ValueError) as exc:
                        raise HTTPException(502, INVALID_FORMAT) from exc
                last_status = response.status_code
                if response.status_code in (401, 403):
                    raise HTTPException(
                        503,
                        "GEMINI_API_KEY không hợp lệ hoặc không có quyền: "
                        f"{google_message(response)}",
                    )
                if response.status_code not in RETRY_STATUS or attempt == len(RETRY_WAITS):
                    errors.append(f"{model} ({response.status_code}): {google_message(response)}")
                    break  # 404 / 429 / 400 hoặc đã thử đủ số lần -> sang model dự phòng
        raise self._failure(last_status, "; ".join(errors))

    @staticmethod
    def _failure(last_status: int, detail: str) -> HTTPException:
        if last_status in RETRY_STATUS:
            return HTTPException(
                503, f"AI của Google đang quá tải, thử lại sau ít phút. ({detail})"
            )
        if last_status == 429:
            return HTTPException(429, f"AI hết lượt miễn phí, thử lại sau ít phút. ({detail})")
        if last_status == 404:
            return HTTPException(
                503, f"Không tìm thấy model AI, hãy đổi GEMINI_MODEL trong .env. ({detail})"
            )
        return HTTPException(502, f"Dịch vụ AI báo lỗi, thử lại sau. ({detail})")
