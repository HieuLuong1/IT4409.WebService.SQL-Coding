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
        self._send_locks: dict[WebSocket, asyncio.Lock] = {}

    def subscribe(self, channel: str, websocket: WebSocket) -> None:
        self._channels[channel].add(websocket)
        self._send_locks.setdefault(websocket, asyncio.Lock())

    def unsubscribe(self, channel: str, websocket: WebSocket) -> None:
        sockets = self._channels.get(channel)
        if sockets is not None:
            sockets.discard(websocket)
            if not sockets:
                self._channels.pop(channel, None)
        if not any(websocket in sockets for sockets in self._channels.values()):
            self._send_locks.pop(websocket, None)

    async def send(self, websocket: WebSocket, message: dict[str, Any]) -> None:
        """Tuần tự hóa snapshot, heartbeat và sự kiện trên cùng kết nối."""
        lock = self._send_locks.setdefault(websocket, asyncio.Lock())
        async with asyncio.timeout(10), lock:
            await websocket.send_json(message)

    async def publish(self, channel: str, message: dict[str, Any]) -> None:
        sockets = list(self._channels.get(channel, ()))
        results = await asyncio.gather(
            *(self.send(ws, message) for ws in sockets), return_exceptions=True
        )
        for ws, result in zip(sockets, results, strict=True):
            if isinstance(result, Exception):
                self.unsubscribe(channel, ws)  # bỏ kết nối đã đứt
                try:
                    async with asyncio.timeout(2):
                        await ws.close(code=1013)
                except (OSError, RuntimeError, TimeoutError):
                    pass

    def publish_from_thread(self, channel: str, message: dict[str, Any]) -> None:
        """Gọi từ endpoint đồng bộ (def) — FastAPI chạy chúng trong worker thread."""
        anyio.from_thread.run(self.publish, channel, message)


hub = RealtimeHub()


def origin_allowed(websocket: WebSocket) -> bool:
    """CORS không áp dụng cho WebSocket nên tự kiểm tra header Origin."""
    origin = websocket.headers.get("origin")
    return origin is None or origin in settings.cors_origin_list
