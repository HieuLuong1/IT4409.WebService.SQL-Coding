from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import Depends, FastAPI, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import settings
from app.core.database import get_db
from app.modules.auth.dependencies import authenticate_websocket
from app.modules.users.models import Role

API = "/api/v1"
DEFAULT_PASSWORD = "Password@123"  # giống conftest
PROFILE = {"full_name": "Nguyễn Văn A", "citizen_id": "001203004567", "date_of_birth": "2004-05-06"}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# --- Đăng nhập -------------------------------------------------------------------------------


def test_login_by_username_or_email(client, make_user):
    make_user("20215001")
    for login in ("20215001", "20215001@example.com", "  20215001@EXAMPLE.com "):
        response = client.post(
            f"{API}/auth/login", json={"login": login, "password": DEFAULT_PASSWORD}
        )
        assert response.status_code == 200, login
        body = response.json()
        assert body["token_type"] == "bearer"
        assert body["access_token"] and body["refresh_token"]
        assert body["user"]["username"] == "20215001"
        assert body["user"]["last_login_at"] is not None


@pytest.mark.parametrize(("login", "password"), [("20215001", "wrong-pass"), ("nobody", "x")])
def test_login_failure_does_not_reveal_which_part_is_wrong(client, make_user, login, password):
    make_user("20215001")
    response = client.post(f"{API}/auth/login", json={"login": login, "password": password})
    assert response.status_code == 401
    assert response.json()["detail"] == "Tài khoản hoặc mật khẩu không đúng"


def test_login_inactive_user(client, make_user):
    make_user("20215001", is_active=False)
    response = client.post(
        f"{API}/auth/login", json={"login": "20215001", "password": DEFAULT_PASSWORD}
    )
    assert response.status_code == 403


# --- Access token ----------------------------------------------------------------------------


def test_me_requires_valid_token(client, make_user, login):
    make_user("20215001")
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.get(f"{API}/auth/me", headers=bearer("garbage")).status_code == 401

    token = login("20215001")["access_token"]
    response = client.get(f"{API}/auth/me", headers=bearer(token))
    assert response.status_code == 200
    assert response.json()["role"] == "student"


def test_expired_access_token_rejected(client, make_user):
    user = make_user("20215001")
    expired = jwt.encode(
        {"sub": str(user.id), "type": "access", "exp": datetime.now(UTC) - timedelta(seconds=1)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert client.get(f"{API}/auth/me", headers=bearer(expired)).status_code == 401


def test_refresh_token_cannot_be_used_as_access_token(client, make_user, login):
    make_user("20215001")
    refresh_token = login("20215001")["refresh_token"]
    assert client.get(f"{API}/auth/me", headers=bearer(refresh_token)).status_code == 401


# --- Refresh / logout ------------------------------------------------------------------------


def test_refresh_rotates_token(client, make_user, login):
    make_user("20215001")
    old = login("20215001")["refresh_token"]

    response = client.post(f"{API}/auth/refresh", json={"refresh_token": old})
    assert response.status_code == 200
    new = response.json()["refresh_token"]
    assert new != old
    assert (
        client.get(f"{API}/auth/me", headers=bearer(response.json()["access_token"])).status_code
        == 200
    )


def test_reusing_rotated_refresh_token_revokes_all_sessions(client, make_user, login):
    make_user("20215001")
    old = login("20215001")["refresh_token"]
    new = client.post(f"{API}/auth/refresh", json={"refresh_token": old}).json()["refresh_token"]

    assert client.post(f"{API}/auth/refresh", json={"refresh_token": old}).status_code == 401
    # Phát hiện dùng lại token cũ -> token mới cũng bị thu hồi
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": new}).status_code == 401


def test_logout_revokes_refresh_token(client, make_user, login):
    make_user("20215001")
    refresh_token = login("20215001")["refresh_token"]
    assert (
        client.post(f"{API}/auth/logout", json={"refresh_token": refresh_token}).status_code == 204
    )
    assert (
        client.post(f"{API}/auth/refresh", json={"refresh_token": refresh_token}).status_code == 401
    )
    # Đăng xuất lần nữa vẫn OK
    assert (
        client.post(f"{API}/auth/logout", json={"refresh_token": refresh_token}).status_code == 204
    )


# --- Lần đăng nhập đầu: đổi mật khẩu + khai báo hồ sơ ----------------------------------------


def test_first_login_flow(client, make_user, login):
    make_user("20215001", onboarded=False)
    tokens = login("20215001")
    assert tokens["user"]["onboarding_required"] is True
    assert tokens["user"]["must_change_password"] is True

    access = tokens["access_token"]
    response = client.post(
        f"{API}/auth/change-password",
        headers=bearer(access),
        json={"current_password": "wrong", "new_password": "NewPass@456"},
    )
    assert response.status_code == 400

    response = client.post(
        f"{API}/auth/change-password",
        headers=bearer(access),
        json={"current_password": DEFAULT_PASSWORD, "new_password": "NewPass@456"},
    )
    assert response.status_code == 200
    access = response.json()["access_token"]
    # Mọi phiên cũ bị đăng xuất
    old_refresh = tokens["refresh_token"]
    assert (
        client.post(f"{API}/auth/refresh", json={"refresh_token": old_refresh}).status_code == 401
    )

    me = client.get(f"{API}/auth/me", headers=bearer(access)).json()
    assert me["must_change_password"] is False
    assert me["onboarding_required"] is True  # còn thiếu hồ sơ

    response = client.post(f"{API}/auth/complete-profile", headers=bearer(access), json=PROFILE)
    assert response.status_code == 200
    assert response.json()["profile_completed"] is True
    assert response.json()["onboarding_required"] is False

    # Khai báo lần 2 bị chặn
    response = client.post(f"{API}/auth/complete-profile", headers=bearer(access), json=PROFILE)
    assert response.status_code == 409


def test_new_password_must_differ(client, make_user, login):
    make_user("20215001", onboarded=False)
    access = login("20215001")["access_token"]
    response = client.post(
        f"{API}/auth/change-password",
        headers=bearer(access),
        json={"current_password": DEFAULT_PASSWORD, "new_password": DEFAULT_PASSWORD},
    )
    assert response.status_code == 400


@pytest.mark.parametrize(
    "override",
    [{"citizen_id": "12345"}, {"citizen_id": "abcdefghijkl"}, {"phone": "123"}, {"full_name": " "}],
)
def test_complete_profile_validation(client, make_user, login, override):
    make_user("20215001", must_change_password=False, onboarded=False)
    access = login("20215001")["access_token"]
    response = client.post(
        f"{API}/auth/complete-profile", headers=bearer(access), json={**PROFILE, **override}
    )
    assert response.status_code == 422


def test_complete_profile_duplicate_citizen_id(client, make_user, login):
    make_user("20215000", citizen_id=PROFILE["citizen_id"])
    make_user("20215001", onboarded=False)
    access = login("20215001")["access_token"]
    response = client.post(f"{API}/auth/complete-profile", headers=bearer(access), json=PROFILE)
    assert response.status_code == 409


def test_admin_does_not_need_profile(client, make_user, login):
    make_user("admin", Role.ADMIN, onboarded=False, must_change_password=False)
    tokens = login("admin")
    assert tokens["user"]["onboarding_required"] is False
    response = client.post(
        f"{API}/auth/complete-profile", headers=bearer(tokens["access_token"]), json=PROFILE
    )
    assert response.status_code == 400


# --- WebSocket -------------------------------------------------------------------------------


@pytest.fixture
def ws_client(session_factory) -> TestClient:
    """App nhỏ có một WebSocket chỉ cho giảng viên/admin, dùng authenticate_websocket."""
    from app.main import app as main_app

    ws_app = FastAPI()
    ws_app.dependency_overrides = main_app.dependency_overrides

    @ws_app.websocket("/ws")
    async def endpoint(websocket: WebSocket, db=Depends(get_db)):
        await websocket.accept()
        user = await authenticate_websocket(websocket, db, roles=(Role.LECTURER, Role.ADMIN))
        if user is None:
            return
        await websocket.send_json({"hello": user.username})
        await websocket.close()

    return TestClient(ws_app)


def test_websocket_auth_success(ws_client, make_user, login):
    make_user("gv01", Role.LECTURER)
    token = login("gv01")["access_token"]
    with ws_client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": token})
        assert ws.receive_json() == {"type": "auth_ok"}
        assert ws.receive_json() == {"hello": "gv01"}


@pytest.mark.parametrize(
    ("username", "message", "code"),
    [
        ("gv01", {"type": "ping"}, 4401),
        ("gv01", {"type": "auth", "token": "garbage"}, 4401),
        ("20215001", None, 4403),  # sinh viên không có quyền
    ],
)
def test_websocket_auth_rejected(ws_client, make_user, login, username, message, code):
    make_user("gv01", Role.LECTURER)
    make_user("20215001")
    if message is None:
        message = {"type": "auth", "token": login(username)["access_token"]}
    with ws_client.websocket_connect("/ws") as ws:
        ws.send_json(message)
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == code
