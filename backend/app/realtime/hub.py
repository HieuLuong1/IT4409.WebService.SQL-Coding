"""Kết nối theo process, hàng đợi hữu hạn và hiện diện theo tài khoản."""

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import anyio.from_thread
from fastapi import WebSocket

from app.core.config import settings


class ConnectionLimitError(Exception):
    pass


@dataclass
class Connection:
    user_id: int | None = None
    student: bool = False
    room_id: int | None = None
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(settings.ws_queue_size))
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    sender: asyncio.Task | None = None


class RealtimeHub:
    def __init__(self) -> None:
        self._channels: dict[str, set[WebSocket]] = defaultdict(set)
        self._connections: dict[WebSocket, Connection] = {}
        self._peak_connections = 0
        self._slow_disconnects = 0
        self._closing: set[asyncio.Task] = set()

    def register(self, websocket, *, user_id=None, student=False, room_id=None):
        if websocket in self._connections:
            return
        if len(self._connections) >= settings.ws_max_connections:
            raise ConnectionLimitError("Máy chủ đã đạt giới hạn kết nối. Vui lòng thử lại sau.")
        if student and room_id is not None:
            online = self.presence(room_id)["onlineUserIds"]
            if str(user_id) not in online and len(online) >= settings.ws_max_students_per_room:
                raise ConnectionLimitError("Phòng đã đạt giới hạn thí sinh trực tuyến.")
        connection = Connection(user_id=user_id, student=student, room_id=room_id)
        self._connections[websocket] = connection
        connection.sender = asyncio.create_task(self._sender(websocket, connection))
        self._peak_connections = max(self._peak_connections, len(self._connections))

    def subscribe(self, channel: str, websocket: WebSocket) -> None:
        self.register(websocket)
        self._channels[channel].add(websocket)

    def unsubscribe(self, channel: str, websocket: WebSocket) -> None:
        sockets = self._channels.get(channel)
        if sockets is not None:
            sockets.discard(websocket)
            if not sockets:
                self._channels.pop(channel, None)
        if not any(websocket in sockets for sockets in self._channels.values()):
            connection = self._connections.pop(websocket, None)
            if connection and connection.sender and connection.sender is not asyncio.current_task():
                connection.sender.cancel()

    async def send(self, websocket: WebSocket, message: dict[str, Any]) -> None:
        connection = self._connections.get(websocket)
        lock = connection.lock if connection else asyncio.Lock()
        async with asyncio.timeout(10), lock:
            await websocket.send_json(message)

    async def _sender(self, websocket, connection):
        try:
            while True:
                message = await connection.queue.get()
                await self.send(websocket, message)
        except (OSError, RuntimeError, TimeoutError):
            await self._close(websocket)

    async def _close(self, websocket):
        try:
            async with asyncio.timeout(2):
                await websocket.close(code=1013)
        except (OSError, RuntimeError, TimeoutError):
            pass

    async def publish(self, channel: str, message: dict[str, Any]) -> None:
        # Client chậm không giữ luồng nộp bài; hàng đợi đầy thì reconnect và đọc lại DB.
        for websocket in tuple(self._channels.get(channel, ())):
            connection = self._connections.get(websocket)
            if connection is None:
                continue
            try:
                connection.queue.put_nowait(message)
            except asyncio.QueueFull:
                self._slow_disconnects += 1
                for subscribed in tuple(self._channels):
                    self.unsubscribe(subscribed, websocket)
                task = asyncio.create_task(self._close(websocket))
                self._closing.add(task)
                task.add_done_callback(self._closing.discard)

    def publish_from_thread(self, channel: str, message: dict[str, Any]) -> None:
        anyio.from_thread.run(self.publish, channel, message)

    def presence(self, room_id: int) -> dict:
        connections = [c for c in self._connections.values() if c.room_id == room_id and c.student]
        return {
            "roomId": str(room_id),
            "onlineUserIds": sorted({str(c.user_id) for c in connections}),
            "connections": len(connections),
            "studentLimit": settings.ws_max_students_per_room,
        }

    def metrics(self) -> dict:
        room_ids = sorted({c.room_id for c in self._connections.values() if c.room_id is not None})
        return {
            "scope": "single_process",
            "connections": len(self._connections),
            "peakConnections": self._peak_connections,
            "onlineStudents": len({c.user_id for c in self._connections.values() if c.student}),
            "connectionLimit": settings.ws_max_connections,
            "studentsPerRoomLimit": settings.ws_max_students_per_room,
            "queueSize": settings.ws_queue_size,
            "slowDisconnects": self._slow_disconnects,
            "benchmarkedCapacity": None,
            "sandboxConcurrentOperations": settings.sandbox_max_concurrent_operations,
            "rooms": [self.presence(room_id) for room_id in room_ids],
        }

    async def shutdown(self):
        await asyncio.gather(
            *(self._close(ws) for ws in tuple(self._connections)), return_exceptions=True
        )
        for channel in tuple(self._channels):
            for websocket in tuple(self._channels.get(channel, ())):
                self.unsubscribe(channel, websocket)
        if self._closing:
            await asyncio.gather(*self._closing, return_exceptions=True)


hub = RealtimeHub()


def origin_allowed(websocket: WebSocket) -> bool:
    origin = websocket.headers.get("origin")
    return origin is None or origin in settings.cors_origin_list
