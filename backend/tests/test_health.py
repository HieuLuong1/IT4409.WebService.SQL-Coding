def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_websocket_ping(client):
    with client.websocket_connect("/api/v1/rooms/ws") as ws:
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
