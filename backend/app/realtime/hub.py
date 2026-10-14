"""Hub WebSocket: quản lý kết nối theo kênh và phát sự kiện tới mọi client của kênh.

Lưu trong bộ nhớ nên chỉ đúng khi backend chạy MỘT instance. Chạy nhiều instance thì
chuyển phần phát sự kiện sang Redis pub/sub hoặc PostgreSQL LISTEN/NOTIFY.
"""

import asyncio
from collections import defaultdict
from typing import Any

import anyio.from_thread
from fastapi import WebSocket

from app.core.config import settings


class RealtimeHub:
    def __init__(self) -> None:
        self._channels: dict[str, set[WebSocket]] = defaultdict(set)

    def subscribe(self, channel: str, websocket: WebSocket) -> None:
        self._channels[channel].add(websocket)

    def unsubscribe(self, channel: str, websocket: WebSocket) -> None:
        self._channels[channel].discard(websocket)

    async def publish(self, channel: str, message: dict[str, Any]) -> None:
        sockets = list(self._channels[channel])
        results = await asyncio.gather(
            *(ws.send_json(message) for ws in sockets), return_exceptions=True
        )
        for ws, result in zip(sockets, results, strict=True):
            if isinstance(result, Exception):
                self.unsubscribe(channel, ws)  # bỏ kết nối đã đứt

    def publish_from_thread(self, channel: str, message: dict[str, Any]) -> None:
        """Gọi từ endpoint đồng bộ (def) — FastAPI chạy chúng trong worker thread."""
        if self._channels[channel]:
            anyio.from_thread.run(self.publish, channel, message)


hub = RealtimeHub()


def origin_allowed(websocket: WebSocket) -> bool:
    """CORS không áp dụng cho WebSocket nên tự kiểm tra header Origin."""
    origin = websocket.headers.get("origin")
    return origin is None or origin in settings.cors_origin_list
