import pytest

from app.modules.users.models import Role

API = "/api/v1"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(make_user, login) -> dict[str, str]:
    make_user("admin", Role.ADMIN)
    return bearer(login("admin")["access_token"])


# --- Phân quyền ------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.STUDENT, Role.LECTURER])
def test_non_admin_forbidden(client, make_user, login, role):
    make_user("someone", role)
    headers = bearer(login("someone")["access_token"])
    assert client.get(f"{API}/users", headers=headers).status_code == 403
    assert (
        client.post(
            f"{API}/users",
            headers=headers,
            json={"username": "x01", "email": "x@a.vn", "role": "student"},
        ).status_code
        == 403
    )


def test_anonymous_unauthorized(client):
    assert client.get(f"{API}/users").status_code == 401


def test_admin_blocked_until_temporary_password_changed(client, make_user, login):
    make_user("admin2", Role.ADMIN, onboarded=False)
    tokens = login("admin2")
    assert client.get(f"{API}/users", headers=bearer(tokens["access_token"])).status_code == 403

    response = client.post(
        f"{API}/auth/change-password",
        headers=bearer(tokens["access_token"]),
        json={"current_password": "Password@123", "new_password": "NewPass@456"},
    )
    access = response.json()["access_token"]
    assert client.get(f"{API}/users", headers=bearer(access)).status_code == 200


# --- "Đăng ký": Admin tạo tài khoản ----------------------------------------------------------


def test_create_user_with_generated_password(client, admin_headers):
    response = client.post(
        f"{API}/users",
        headers=admin_headers,
        json={"username": "SV20215001", "email": "An.NV@SIS.hust.edu.vn", "role": "student"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["username"] == "sv20215001"
    assert body["email"] == "an.nv@sis.hust.edu.vn"
    assert body["must_change_password"] is True
    assert body["onboarding_required"] is True
    temp_password = body["initial_password"]
    assert temp_password

    response = client.post(
        f"{API}/auth/login", json={"login": "an.nv@sis.hust.edu.vn", "password": temp_password}
    )
    assert response.status_code == 200


def test_create_user_with_given_password(client, admin_headers):
    response = client.post(
        f"{API}/users",
        headers=admin_headers,
        json={
            "username": "gv01",
            "email": "gv01@hust.edu.vn",
            "role": "lecturer",
            "password": "Lecturer@1",
        },
    )
    assert response.status_code == 201
    assert response.json()["initial_password"] is None
    login = client.post(f"{API}/auth/login", json={"login": "gv01", "password": "Lecturer@1"})
    assert login.status_code == 200


@pytest.mark.parametrize(
    ("payload", "detail"),
    [
        ({"username": "ADMIN", "email": "new@a.vn"}, "Username đã tồn tại"),
        ({"username": "new01", "email": "admin@example.com"}, "Email đã được sử dụng"),
    ],
)
def test_create_user_duplicate(client, admin_headers, payload, detail):
    response = client.post(
        f"{API}/users", headers=admin_headers, json={**payload, "role": "student"}
    )
    assert response.status_code == 409
    assert response.json()["detail"] == detail


@pytest.mark.parametrize(
    "payload",
    [
        {"username": "ab", "email": "a@a.vn", "role": "student"},  # quá ngắn
        {"username": "có dấu", "email": "a@a.vn", "role": "student"},
        {"username": "abc", "email": "not-an-email", "role": "student"},
        {"username": "abc", "email": "a@a.vn", "role": "superuser"},
        {"username": "abc", "email": "a@a.vn", "role": "student", "password": "short"},
    ],
)
def test_create_user_validation(client, admin_headers, payload):
    assert client.post(f"{API}/users", headers=admin_headers, json=payload).status_code == 422


# --- Danh sách / sửa / khoá / cấp lại mật khẩu -----------------------------------------------


def test_list_users_filter_and_paginate(client, admin_headers, make_user):
    make_user("20215001", full_name="Nguyễn Văn An")
    make_user("20215002", full_name="Trần Thị Bình")
    make_user("gv01", Role.LECTURER)

    body = client.get(f"{API}/users", headers=admin_headers, params={"role": "student"}).json()
    assert body["total"] == 2
    assert [u["username"] for u in body["items"]] == ["20215001", "20215002"]

    body = client.get(f"{API}/users", headers=admin_headers, params={"q": "2021500"}).json()
    assert body["total"] == 2

    body = client.get(
        f"{API}/users", headers=admin_headers, params={"limit": 1, "offset": 1}
    ).json()
    assert body["total"] == 4
    assert len(body["items"]) == 1


def test_get_user_not_found(client, admin_headers):
    assert client.get(f"{API}/users/999", headers=admin_headers).status_code == 404


def test_deactivate_user_logs_them_out(client, admin_headers, make_user, login):
    user = make_user("20215001")
    tokens = login("20215001")

    response = client.patch(
        f"{API}/users/{user.id}", headers=admin_headers, json={"is_active": False}
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    # Access token còn hạn cũng bị chặn ngay, refresh token bị thu hồi
    assert client.get(f"{API}/auth/me", headers=bearer(tokens["access_token"])).status_code == 401
    refresh = client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 401


def test_admin_cannot_lock_or_demote_self(client, admin_headers):
    me = client.get(f"{API}/auth/me", headers=admin_headers).json()
    for payload in ({"is_active": False}, {"role": "lecturer"}):
        response = client.patch(f"{API}/users/{me['id']}", headers=admin_headers, json=payload)
        assert response.status_code == 400


def test_update_user_profile_fields(client, admin_headers, make_user):
    user = make_user("20215001")
    make_user("20215002", citizen_id="001203004567")

    response = client.patch(
        f"{API}/users/{user.id}",
        headers=admin_headers,
        json={"full_name": "Lê Văn C", "role": "lecturer"},
    )
    assert response.status_code == 200
    assert response.json()["full_name"] == "Lê Văn C"
    assert response.json()["role"] == "lecturer"

    response = client.patch(
        f"{API}/users/{user.id}", headers=admin_headers, json={"citizen_id": "001203004567"}
    )
    assert response.status_code == 409


def test_reset_password(client, admin_headers, make_user, login):
    user = make_user("20215001")
    old_tokens = login("20215001")

    response = client.post(f"{API}/users/{user.id}/reset-password", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["must_change_password"] is True
    new_password = body["initial_password"]

    assert (
        client.post(
            f"{API}/auth/login", json={"login": "20215001", "password": "Password@123"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            f"{API}/auth/refresh", json={"refresh_token": old_tokens["refresh_token"]}
        ).status_code
        == 401
    )
    assert login("20215001", new_password)["user"]["onboarding_required"] is True
