import pytest

from app.modules.users.models import Role, User

API = "/api/v1"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(make_user, login) -> dict[str, str]:
    make_user("admin", Role.ADMIN)
    return bearer(login("admin", role="admin")["access_token"])


# --- Phân quyền ------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.STUDENT, Role.TEACHER])
def test_non_admin_forbidden(client, make_user, login, role):
    make_user("someone", role)
    headers = bearer(login("someone")["access_token"])
    assert client.get(f"{API}/users", headers=headers).status_code == 403
    body = {"username": "x01", "role": "student", "full_name": "Sinh Viên X"}
    assert client.post(f"{API}/users", headers=headers, json=body).status_code == 403


def test_anonymous_unauthorized(client):
    assert client.get(f"{API}/users").status_code == 401


# --- "Đăng ký": Admin tạo tài khoản ----------------------------------------------------------


def test_create_student_writes_users_and_students(client, admin_headers, session_factory):
    response = client.post(
        f"{API}/users",
        headers=admin_headers,
        json={
            "username": "20213342",
            "role": "student",
            "full_name": "Nguyễn Văn An",
            "major": "Kỹ thuật Phần mềm",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["role"] == "student"
    assert body["major"] == "Kỹ thuật Phần mềm"
    temp_password = body["initial_password"]
    assert temp_password

    with session_factory() as db:
        user = db.get(User, body["id"])
        assert user.role_record.role_name == "Student"
        assert user.student.fullname == "Nguyễn Văn An"
        assert user.teacher is None

    login = client.post(
        f"{API}/auth/login",
        json={"username": "20213342", "password": temp_password, "role": "student"},
    )
    assert login.status_code == 200


def test_create_teacher_with_given_password(client, admin_headers, session_factory):
    response = client.post(
        f"{API}/users",
        headers=admin_headers,
        json={
            "username": "Dung.Do",
            "role": "teacher",
            "password": "Teacher@123",
            "full_name": "Đỗ Tiến Dũng",
            "identity_id": "GV2026002",
            "gender": "Male",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["username"] == "dung.do"
    assert body["initial_password"] is None
    assert (body["identity_id"], body["gender"]) == ("GV2026002", "Male")
    with session_factory() as db:
        assert db.get(User, body["id"]).teacher.fullname == "Đỗ Tiến Dũng"


def test_create_role_missing_in_roles_table(client, admin_headers, session_factory):
    """DB mới chỉ nạp setup.sql (bảng roles trống) -> tự tạo dòng vai trò."""
    from app.modules.users.models import RoleRecord

    with session_factory() as db:
        db.delete(db.query(RoleRecord).filter_by(role_name="Teacher").one())
        db.commit()
    body = {"username": "gv02", "role": "teacher", "full_name": "Giảng Viên Hai"}
    assert client.post(f"{API}/users", headers=admin_headers, json=body).status_code == 201


@pytest.mark.parametrize(
    ("payload", "detail"),
    [
        (
            {"username": "ADMIN", "role": "student", "full_name": "Trùng Tên"},
            "Tên đăng nhập đã tồn tại",
        ),
        (
            {"username": "gv99", "role": "teacher", "full_name": "GV", "identity_id": "GV001"},
            "Mã định danh giảng viên đã tồn tại",
        ),
    ],
)
def test_create_user_duplicate(client, admin_headers, make_user, payload, detail):
    make_user("gv01", Role.TEACHER, identity_id="GV001")
    response = client.post(f"{API}/users", headers=admin_headers, json=payload)
    assert response.status_code == 409
    assert response.json()["detail"] == detail


@pytest.mark.parametrize(
    "payload",
    [
        {"username": "ab", "role": "student", "full_name": "Quá Ngắn"},
        {"username": "có dấu", "role": "student", "full_name": "Sai Định Dạng"},
        {"username": "abc", "role": "superuser", "full_name": "Sai Vai Trò"},
        {"username": "abc", "role": "student"},  # thiếu họ tên
        {"username": "abc", "role": "student", "full_name": "SV", "identity_id": "X"},
        {"username": "abc", "role": "teacher", "full_name": "GV", "major": "CNTT"},
        {"username": "abc", "role": "student", "full_name": "SV A", "password": "short"},
    ],
)
def test_create_user_validation(client, admin_headers, payload):
    assert client.post(f"{API}/users", headers=admin_headers, json=payload).status_code == 422


# --- Danh sách / sửa / cấp lại mật khẩu ------------------------------------------------------


def test_list_users_filter_and_paginate(client, admin_headers, make_user):
    make_user("20215001", full_name="Nguyễn Văn An")
    make_user("20215002", full_name="Trần Thị Bình")
    make_user("gv01", Role.TEACHER, full_name="Nguyễn Thị Oanh")

    body = client.get(f"{API}/users", headers=admin_headers, params={"role": "student"}).json()
    assert body["total"] == 2
    assert [u["username"] for u in body["items"]] == ["20215001", "20215002"]

    body = client.get(f"{API}/users", headers=admin_headers, params={"q": "nguyễn"}).json()
    assert {u["username"] for u in body["items"]} == {"20215001", "gv01"}

    body = client.get(
        f"{API}/users", headers=admin_headers, params={"limit": 1, "offset": 1}
    ).json()
    assert body["total"] == 4
    assert len(body["items"]) == 1


def test_get_user_not_found(client, admin_headers):
    assert client.get(f"{API}/users/999", headers=admin_headers).status_code == 404


def test_update_profile(client, admin_headers, make_user):
    student = make_user("20215001")
    teacher = make_user("gv01", Role.TEACHER, identity_id="GV001")
    make_user("gv02", Role.TEACHER, identity_id="GV002")

    response = client.patch(
        f"{API}/users/{student.user_id}",
        headers=admin_headers,
        json={"full_name": "Lê Văn C", "major": "CNTT"},
    )
    assert response.status_code == 200
    assert (response.json()["full_name"], response.json()["major"]) == ("Lê Văn C", "CNTT")

    # Trường không thuộc vai trò / trùng mã định danh
    bad = client.patch(
        f"{API}/users/{student.user_id}", headers=admin_headers, json={"gender": "Male"}
    )
    assert bad.status_code == 400
    dup = client.patch(
        f"{API}/users/{teacher.user_id}", headers=admin_headers, json={"identity_id": "GV002"}
    )
    assert dup.status_code == 409


def test_reset_password(client, admin_headers, make_user, login):
    user = make_user("20215001")
    response = client.post(f"{API}/users/{user.user_id}/reset-password", headers=admin_headers)
    assert response.status_code == 200
    new_password = response.json()["initial_password"]

    old = client.post(
        f"{API}/auth/login", json={"username": "20215001", "password": "Password@123"}
    )
    assert old.status_code == 401
    assert login("20215001", new_password)["user"]["username"] == "20215001"
