from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
import pytest
from fastapi import Depends, FastAPI, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import settings
from app.core.database import get_db
from app.modules.auth.dependencies import authenticate_websocket
from app.modules.users.models import Role, User

API = "/api/v1"
DEFAULT_PASSWORD = "Password@123"  # giống conftest
LOGIN_FAILED = "Thông tin đăng nhập hoặc mật khẩu chưa chính xác"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def post_login(client, **body):
    return client.post(f"{API}/auth/login", json={"password": DEFAULT_PASSWORD, **body})


# --- Đăng nhập -------------------------------------------------------------------------------


def test_login_success_returns_user_profile(client, make_user):
    make_user("20213342", full_name="Nguyễn Văn An", major="Khoa học Máy tính")
    response = post_login(client, username="20213342", role="student")
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.access_token_expire_minutes * 60
    assert body["user"] == {
        "id": body["user"]["id"],
        "username": "20213342",
        "email": None,
        "role": "student",
        "full_name": "Nguyễn Văn An",
        "major": "Khoa học Máy tính",
        "identity_id": None,
        "gender": None,
        "created_at": body["user"]["created_at"],
    }


def test_login_username_case_insensitive(client, make_user):
    make_user("oanh.nguyen", Role.TEACHER, identity_id="GV2026001")
    assert post_login(client, username="  Oanh.Nguyen ").status_code == 200


def test_remember_me_gives_longer_token(client, make_user):
    make_user("20213342")
    body = post_login(client, username="20213342", remember=True).json()
    assert body["expires_in"] == settings.remember_me_expire_days * 86400


@pytest.mark.parametrize(
    ("username", "password", "role"),
    [
        ("20213342", "sai-mat-khau", "student"),  # sai mật khẩu
        ("khong-ton-tai", DEFAULT_PASSWORD, "student"),  # sai tài khoản
        ("20213342", DEFAULT_PASSWORD, "teacher"),  # chọn sai tab vai trò
        ("20213342", DEFAULT_PASSWORD, "admin"),
    ],
)
def test_login_failure_same_message(client, make_user, username, password, role):
    make_user("20213342")
    response = client.post(
        f"{API}/auth/login", json={"username": username, "password": password, "role": role}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == LOGIN_FAILED


def test_mock_data_placeholder_hash_cannot_login(client, session_factory, make_user):
    """mockdata.sql chứa hash bcrypt tượng trưng -> không đăng nhập được, không lỗi 500."""
    user = make_user("admin", Role.ADMIN)
    with session_factory() as db:
        db.get(
            User, user.user_id
        ).password_hash = "$2b$12$e8Yx9XGkY7W7vKqZ7K0.DeaCfa9Lg7NkjE1rL6qHwFq8zYyVvFzSy"
        db.commit()
    for password in ("admin", "password123"):
        assert post_login(client, username="admin", password=password).status_code == 401


def test_bcrypt_hash_is_upgraded_to_argon2(client, session_factory, make_user):
    user = make_user("20213342")
    with session_factory() as db:
        db.get(User, user.user_id).password_hash = bcrypt.hashpw(
            DEFAULT_PASSWORD.encode(), bcrypt.gensalt(rounds=4)
        ).decode()
        db.commit()
    assert post_login(client, username="20213342").status_code == 200
    with session_factory() as db:
        assert db.get(User, user.user_id).password_hash.startswith("$argon2")


def test_unknown_role_name_in_db_is_rejected(client, session_factory, make_user):
    user = make_user("20213342")
    with session_factory() as db:
        db.get(User, user.user_id).role_record.role_name = "Guest"
        db.commit()
    assert post_login(client, username="20213342").status_code == 401


# --- Access token ----------------------------------------------------------------------------


def test_me_requires_valid_token(client, make_user, login):
    make_user("20213342")
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.get(f"{API}/auth/me", headers=bearer("garbage")).status_code == 401
    token = login("20213342")["access_token"]
    response = client.get(f"{API}/auth/me", headers=bearer(token))
    assert response.status_code == 200
    assert response.json()["username"] == "20213342"


def test_expired_token_rejected(client, make_user):
    user = make_user("20213342")
    expired = jwt.encode(
        {
            "sub": str(user.user_id),
            "type": "access",
            "exp": datetime.now(UTC) - timedelta(seconds=1),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert client.get(f"{API}/auth/me", headers=bearer(expired)).status_code == 401


def test_deleted_user_token_rejected(client, session_factory, make_user, login):
    user = make_user("20213342")
    token = login("20213342")["access_token"]
    with session_factory() as db:
        db.delete(db.get(User, user.user_id))
        db.commit()
    assert client.get(f"{API}/auth/me", headers=bearer(token)).status_code == 401


# --- Đổi mật khẩu ----------------------------------------------------------------------------


def test_change_password(client, make_user, login):
    make_user("20213342")
    headers = bearer(login("20213342")["access_token"])

    wrong = {"current_password": "sai", "new_password": "NewPass@456"}
    assert (
        client.post(f"{API}/auth/change-password", headers=headers, json=wrong).status_code == 400
    )
    same = {"current_password": DEFAULT_PASSWORD, "new_password": DEFAULT_PASSWORD}
    assert client.post(f"{API}/auth/change-password", headers=headers, json=same).status_code == 400
    short = {"current_password": DEFAULT_PASSWORD, "new_password": "123"}
    assert (
        client.post(f"{API}/auth/change-password", headers=headers, json=short).status_code == 422
    )

    ok = {"current_password": DEFAULT_PASSWORD, "new_password": "NewPass@456"}
    assert client.post(f"{API}/auth/change-password", headers=headers, json=ok).status_code == 204
    assert post_login(client, username="20213342").status_code == 401
    assert post_login(client, username="20213342", password="NewPass@456").status_code == 200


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
        user = await authenticate_websocket(websocket, db, roles=(Role.TEACHER, Role.ADMIN))
        if user is None:
            return
        await websocket.send_json({"hello": user.username})
        await websocket.close()

    return TestClient(ws_app)


def test_websocket_auth_success(ws_client, make_user, login):
    make_user("gv01", Role.TEACHER)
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
        ("20213342", None, 4403),  # sinh viên không có quyền
    ],
)
def test_websocket_auth_rejected(ws_client, make_user, login, username, message, code):
    make_user("gv01", Role.TEACHER)
    make_user("20213342")
    if message is None:
        message = {"type": "auth", "token": login(username)["access_token"]}
    with ws_client.websocket_connect("/ws") as ws:
        ws.send_json(message)
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == code


# --- Quên mật khẩu (trang đăng nhập) ----------------------------------------------------------


def post_forgot(client, username: str):
    return client.post(f"{API}/auth/forgot-password", json={"username": username})


def test_forgot_password_emails_new_password(client, make_user, login, outbox):
    make_user("20215101", email="sv5101@hust.vn", full_name="Nguyễn Văn Quên")
    response = post_forgot(client, " 20215101 ")
    assert response.status_code == 200
    assert response.json()["detail"] == "Đã gửi mật khẩu mới tới sv***@hust.vn"

    mail = outbox.sent[-1]
    assert mail["to"] == "sv5101@hust.vn"
    assert mail["reason"] == "forgot"
    new_password = mail["password"]
    assert post_login(client, username="20215101").status_code == 401
    assert login("20215101", new_password)["user"]["username"] == "20215101"


def test_forgot_password_unknown_username(client, outbox):
    response = post_forgot(client, "khong-ton-tai")
    assert response.status_code == 404
    assert response.json()["detail"] == "Tên đăng nhập không tồn tại"
    assert outbox.sent == []


def test_forgot_password_requires_email(client, make_user, outbox):
    make_user("sv5102")  # chưa có email
    response = post_forgot(client, "sv5102")
    assert response.status_code == 400
    assert "chưa có email" in response.json()["detail"]
    assert outbox.sent == []
    assert post_login(client, username="sv5102").status_code == 200  # mật khẩu cũ giữ nguyên


def test_forgot_password_cooldown_per_username(client, make_user, outbox):
    make_user("sv5103", email="sv5103@hust.vn")
    assert post_forgot(client, "sv5103").status_code == 200
    again = post_forgot(client, "SV5103")
    assert again.status_code == 429
    assert int(again.headers["Retry-After"]) > 0
    assert len(outbox.sent) == 1


def test_forgot_password_keeps_old_password_when_email_fails(client, make_user, outbox):
    make_user("sv5104", email="fail5104@hust.vn")
    outbox.refuse.add("fail5104@hust.vn")
    response = post_forgot(client, "sv5104")
    assert response.status_code == 503
    assert post_login(client, username="sv5104").status_code == 200
    # Gửi lỗi không tính vào giới hạn: sửa xong email server có thể thử lại ngay
    outbox.refuse.clear()
    assert post_forgot(client, "sv5104").status_code == 200
    assert outbox.sent[-1]["username"] == "sv5104"


def test_forgot_password_when_smtp_not_configured(client, make_user, outbox):
    make_user("sv5105", email="sv5105@hust.vn")
    outbox.configured = False
    assert post_forgot(client, "sv5105").status_code == 503
    assert post_login(client, username="sv5105").status_code == 200
