import pytest
from starlette.websockets import WebSocketDisconnect

from app.modules.rooms import router as rooms_router


@pytest.fixture
def rooms_client(client, session_factory, monkeypatch):
    monkeypatch.setattr(rooms_router, "SessionLocal", session_factory)
    return client


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_websocket_ping(rooms_client, make_user, login):
    user = make_user("20213342")
    token = login(user.username)["access_token"]

    with rooms_client.websocket_connect("/api/v1/rooms/ws") as ws:
        ws.send_json({"type": "auth", "token": token})
        assert ws.receive_json() == {"type": "auth_ok"}
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}


def test_websocket_requires_auth(rooms_client):
    with rooms_client.websocket_connect("/api/v1/rooms/ws") as ws:
        ws.send_json({"type": "ping"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401
