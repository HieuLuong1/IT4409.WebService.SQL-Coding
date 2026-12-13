import pytest
from pydantic import ValidationError

from app.modules.users.models import Role, User
from app.modules.users.schemas import BulkCreateRequest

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


def test_create_student_writes_users_and_students(client, admin_headers, session_factory, outbox):
    response = client.post(
        f"{API}/users",
        headers=admin_headers,
        json={
            "username": "20213342",
            "role": "student",
            "email": "an.nv213342@sis.hust.edu.vn",
            "full_name": "Nguyễn Văn An",
            "major": "Kỹ thuật Phần mềm",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["role"] == "student"
    assert body["major"] == "Kỹ thuật Phần mềm"
    assert "initial_password" not in body  # Admin không nhận mật khẩu
    temp_password = outbox.password_for("20213342")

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


def test_create_teacher_ignores_admin_password(client, admin_headers, session_factory, outbox):
    response = client.post(
        f"{API}/users",
        headers=admin_headers,
        json={
            "username": "Dung.Do",
            "role": "teacher",
            "email": "dung.do@hust.edu.vn",
            "password": "Teacher@123",  # Admin không đặt được mật khẩu: bị bỏ qua
            "full_name": "Đỗ Tiến Dũng",
            "identity_id": "GV2026002",
            "gender": "Male",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["username"] == "dung.do"
    assert outbox.password_for("dung.do") != "Teacher@123"
    assert (body["identity_id"], body["gender"]) == ("GV2026002", "Male")
    with session_factory() as db:
        assert db.get(User, body["id"]).teacher.fullname == "Đỗ Tiến Dũng"


def test_create_role_missing_in_roles_table(client, admin_headers, session_factory):
    """DB mới chỉ nạp setup.sql (bảng roles trống) -> tự tạo dòng vai trò."""
    from app.modules.users.models import RoleRecord

    with session_factory() as db:
        db.delete(db.query(RoleRecord).filter_by(role_name="Teacher").one())
        db.commit()
    body = {"username": "gv02", "role": "teacher", "full_name": "GV Hai", "email": "gv02@hust.vn"}
    assert client.post(f"{API}/users", headers=admin_headers, json=body).status_code == 201


@pytest.mark.parametrize(
    ("payload", "detail"),
    [
        (
            {"username": "ADMIN", "role": "student", "full_name": "Trùng Tên", "email": "a@b.vn"},
            "Tên đăng nhập đã tồn tại",
        ),
        (
            {
                "username": "gv99",
                "role": "teacher",
                "full_name": "GV",
                "identity_id": "GV001",
                "email": "gv99@hust.vn",
            },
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
        {"username": "abc", "role": "teacher", "full_name": "GV A"},  # thiếu email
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


def test_reset_password(client, admin_headers, make_user, login, outbox):
    user = make_user("20215001", email="sv5001@hust.vn")
    response = client.post(f"{API}/users/{user.user_id}/reset-password", headers=admin_headers)
    assert response.status_code == 200
    assert "initial_password" not in response.json()
    assert outbox.sent[-1]["reason"] == "reset"
    new_password = outbox.password_for("20215001")

    old = client.post(
        f"{API}/auth/login", json={"username": "20215001", "password": "Password@123"}
    )
    assert old.status_code == 401
    assert login("20215001", new_password)["user"]["username"] == "20215001"


# --- Dashboard: thống kê ---------------------------------------------------------------------


def test_stats_counts_roles_and_recent(client, admin_headers, make_user):
    make_user("sv01", Role.STUDENT)
    make_user("sv02", Role.STUDENT)
    make_user("gv01", Role.TEACHER, identity_id="GV01")
    body = client.get(f"{API}/users/stats", headers=admin_headers).json()
    assert body["total"] == 4
    assert body["by_role"] == {"admin": 1, "teacher": 1, "student": 2}
    assert body["created_last_7_days"] == 4
    assert {user["username"] for user in body["recent"]} == {"admin", "sv01", "sv02", "gv01"}
    # Test chỉ dựng bảng người dùng -> không có số liệu phòng/lượt làm bài
    assert body["activity"] is None


def test_stats_admin_only(client, make_user, login):
    make_user("gv02", Role.TEACHER)
    headers = bearer(login("gv02")["access_token"])
    assert client.get(f"{API}/users/stats", headers=headers).status_code == 403


# --- Tạo theo danh sách ----------------------------------------------------------------------


def test_bulk_create_students_from_mssv(client, admin_headers, session_factory, outbox):
    rows = [
        # Cột 1 là MSSV: tên đăng nhập + email sinh theo quy tắc Teams HUST
        {"username": "20225751", "full_name": "Đặng Kim Ngân", "extra": "KHMT"},
        {"username": "20235713", "full_name": " Nguyễn Quốc Nhật Minh ", "email": "bo@qua.vn"},
    ]
    response = client.post(
        f"{API}/users/bulk", headers=admin_headers, json={"role": "student", "users": rows}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["errors"] == []
    created = body["created"]
    assert [(u["username"], u["full_name"], u["major"], u["email"]) for u in created] == [
        ("ngan.dk225751", "Đặng Kim Ngân", "KHMT", "ngan.dk225751@sis.hust.edu.vn"),
        ("minh.nqn235713", "Nguyễn Quốc Nhật Minh", None, "minh.nqn235713@sis.hust.edu.vn"),
    ]
    assert all("initial_password" not in u for u in created)
    assert [m["to"] for m in outbox.sent] == [u["email"] for u in created]
    with session_factory() as db:
        assert db.query(User).count() == 3


def test_bulk_create_teachers_uses_extra_as_identity(client, admin_headers):
    rows = [{"username": "gv100", "full_name": "Lê Hoa", "extra": "GV0100", "email": "h@a.vn"}]
    body = client.post(
        f"{API}/users/bulk", headers=admin_headers, json={"role": "teacher", "users": rows}
    ).json()
    assert body["created"][0]["identity_id"] == "GV0100"


def test_bulk_create_skips_bad_rows_and_creates_the_rest(
    client, admin_headers, make_user, session_factory
):
    make_user("hieu.lq235711", Role.STUDENT, full_name="Lương Quý Hiếu")
    rows = [
        {"username": "20225751", "full_name": "Đặng Kim Ngân"},
        {"username": "20225751", "full_name": "Đặng Kim Ngân"},  # lặp dòng trên
        {"username": "20235711", "full_name": "Lương Quý Hiếu"},  # đã có tài khoản
        {"username": "2023571", "full_name": "Thiếu Số"},  # MSSV 7 số
        {"username": "20230009", "full_name": ""},  # thiếu họ tên
        {"username": "20230010", "full_name": "Trần Bình"},
    ]
    response = client.post(
        f"{API}/users/bulk", headers=admin_headers, json={"role": "student", "users": rows}
    )
    assert response.status_code == 200
    body = response.json()
    assert [u["username"] for u in body["created"]] == ["ngan.dk225751", "binh.t230010"]
    errors = {e["row"]: (e["username"], e["errors"]) for e in body["errors"]}
    assert errors == {
        2: ("ngan.dk225751", ["Trùng tên đăng nhập với dòng trước trong danh sách"]),
        3: ("hieu.lq235711", ["Tên đăng nhập đã tồn tại"]),
        4: ("2023571", ["MSSV phải gồm đúng 8 chữ số"]),
        5: ("20230009", ["Giảng viên/sinh viên phải có họ tên"]),
    }
    with session_factory() as db:
        assert db.query(User).count() == 4  # admin + hieu + 2 dòng hợp lệ


def test_bulk_create_teachers_skip_duplicate_email(client, admin_headers):
    rows = [
        {"username": "hoa.le", "full_name": "Lê Thị Hoa", "email": "hoa@hust.edu.vn"},
        {"username": "nam.tran", "full_name": "Trần Nam", "email": "HOA@hust.edu.vn"},
        {"username": "x", "full_name": "Ngắn"},
        {"username": "an.vu", "full_name": "Vũ An", "email": "sai-email"},
        {"username": "binh.le", "full_name": "Lê Bình"},  # thiếu email
    ]
    body = client.post(
        f"{API}/users/bulk", headers=admin_headers, json={"role": "teacher", "users": rows}
    ).json()
    assert [u["username"] for u in body["created"]] == ["hoa.le"]
    assert {e["row"]: e["errors"] for e in body["errors"]} == {
        2: ["Trùng email với dòng trước trong danh sách"],
        3: ["Tên đăng nhập: tối thiểu 3 ký tự"],
        4: ["Email: không đúng định dạng"],
        5: ["Email: bắt buộc để gửi mật khẩu cho người dùng"],
    }


@pytest.mark.parametrize(
    "payload",
    [
        {"role": "admin", "users": [{"username": "ad100", "full_name": "x"}]},
        {"role": "student", "users": []},
    ],
)
def test_bulk_create_rejects_admin_role_and_empty_list(client, admin_headers, payload):
    assert client.post(f"{API}/users/bulk", headers=admin_headers, json=payload).status_code == 422


def test_bulk_limit_matches_gmail_daily_quota():
    """Gmail cá nhân: 500 email / 24 giờ -> nhận đúng 500 dòng, 501 dòng bị từ chối."""
    row = {"username": "20230001", "full_name": "Nguyễn Văn An"}
    assert len(BulkCreateRequest(role=Role.STUDENT, users=[row] * 500).users) == 500
    with pytest.raises(ValidationError):
        BulkCreateRequest(role=Role.STUDENT, users=[row] * 501)


def test_bulk_create_admin_only(client, make_user, login):
    make_user("gv300", Role.TEACHER)
    headers = bearer(login("gv300")["access_token"])
    payload = {"role": "student", "users": [{"username": "sv300", "full_name": "A B"}]}
    assert client.post(f"{API}/users/bulk", headers=headers, json=payload).status_code == 403


# --- Email --------------------------------------------------------------------------------------


def test_create_with_email_and_duplicate_email(client, admin_headers):
    body = {"username": "sv400", "role": "student", "full_name": "Email Test", "email": "X@Y.vn"}
    created = client.post(f"{API}/users", headers=admin_headers, json=body)
    assert created.status_code == 201
    assert created.json()["email"] == "x@y.vn"
    again = {**body, "username": "sv401"}
    response = client.post(f"{API}/users", headers=admin_headers, json=again)
    assert response.status_code == 409
    assert response.json()["detail"] == "Email đã được dùng cho tài khoản khác"


def test_update_email_for_admin_account(client, admin_headers, make_user):
    admin_id = client.get(f"{API}/auth/me", headers=admin_headers).json()["id"]
    response = client.patch(
        f"{API}/users/{admin_id}", headers=admin_headers, json={"email": "boss@hust.vn"}
    )
    assert response.status_code == 200
    assert response.json()["email"] == "boss@hust.vn"


def test_password_goes_only_to_user_email(client, admin_headers, login, outbox):
    body = {"username": "sv500", "role": "student", "full_name": "Mail Test", "email": "m@t.vn"}
    created = client.post(f"{API}/users", headers=admin_headers, json=body).json()
    assert set(created) & {"initial_password", "password", "email_status"} == set()
    [mail] = outbox.sent
    assert {k: mail[k] for k in ("to", "username", "full_name", "reason")} == {
        "to": "m@t.vn",
        "username": "sv500",
        "full_name": "Mail Test",
        "reason": "created",
    }
    assert login("sv500", mail["password"])["user"]["username"] == "sv500"


def test_create_rolled_back_when_email_fails(client, admin_headers, session_factory, outbox):
    outbox.refuse.add("bad@t.vn")
    body = {"username": "sv501", "role": "student", "full_name": "Mail Lỗi", "email": "bad@t.vn"}
    response = client.post(f"{API}/users", headers=admin_headers, json=body)
    assert response.status_code == 502
    assert "Tài khoản chưa được tạo" in response.json()["detail"]
    with session_factory() as db:
        assert db.query(User).filter_by(username="sv501").first() is None


def test_create_needs_smtp_configured(client, admin_headers, session_factory, outbox):
    outbox.configured = False
    body = {"username": "sv502", "role": "student", "full_name": "Chưa SMTP", "email": "c@t.vn"}
    response = client.post(f"{API}/users", headers=admin_headers, json=body)
    assert response.status_code == 503
    assert "chưa cấu hình gửi email" in response.json()["detail"]
    with session_factory() as db:
        assert db.query(User).count() == 1  # chỉ admin


def test_reset_password_keeps_old_one_when_email_fails(
    client, admin_headers, make_user, login, outbox
):
    user = make_user("sv503", email="fail@t.vn")
    outbox.refuse.add("fail@t.vn")
    response = client.post(f"{API}/users/{user.user_id}/reset-password", headers=admin_headers)
    assert response.status_code == 502
    assert "Mật khẩu cũ vẫn được giữ nguyên" in response.json()["detail"]
    assert login("sv503")["user"]["username"] == "sv503"


def test_reset_password_requires_email(client, admin_headers, make_user, outbox):
    user = make_user("sv504")
    response = client.post(f"{API}/users/{user.user_id}/reset-password", headers=admin_headers)
    assert response.status_code == 400
    assert "chưa có email" in response.json()["detail"]
    assert outbox.sent == []


def test_bulk_create_skips_rows_whose_email_fails(client, admin_headers, session_factory, outbox):
    outbox.refuse.add("ngan.dk225751@sis.hust.edu.vn")
    rows = [
        {"username": "20225751", "full_name": "Đặng Kim Ngân"},
        {"username": "20230010", "full_name": "Trần Bình"},
    ]
    body = client.post(
        f"{API}/users/bulk", headers=admin_headers, json={"role": "student", "users": rows}
    ).json()
    assert [u["username"] for u in body["created"]] == ["binh.t230010"]
    assert body["errors"] == [
        {
            "row": 1,
            "username": "ngan.dk225751",
            "errors": [
                "Không gửi được email: Máy chủ email từ chối địa chỉ ngan.dk225751@sis.hust.edu.vn"
            ],
        }
    ]
    with session_factory() as db:
        assert db.query(User).filter_by(username="ngan.dk225751").first() is None


def test_bulk_create_needs_smtp_configured(client, admin_headers, outbox):
    outbox.configured = False
    payload = {"role": "student", "users": [{"username": "20225751", "full_name": "A B"}]}
    response = client.post(f"{API}/users/bulk", headers=admin_headers, json=payload)
    assert response.status_code == 503
    assert "Chưa tạo tài khoản nào" in response.json()["detail"]


def test_credentials_email_content():
    from app.integrations import mailer

    message = mailer.build_message(
        to="m@t.vn",
        username="sv500",
        full_name="Mail Test",
        password="Abc123xyz789",
        reason="created",
    )
    assert message["To"] == "m@t.vn"
    body = message.get_content()
    assert "sv500" in body and "Abc123xyz789" in body and "/login" in body


# --- Quy tắc tên đăng nhập HUST ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("full_name", "mssv", "username"),
    [
        ("Đặng Kim Ngân", "20225751", "ngan.dk225751"),
        ("Lương Quý Hiếu", "20235711", "hieu.lq235711"),  # khớp mockdata.sql
        ("Nguyễn Tiến Đạt", "20235712", "dat.nt235712"),
        ("Nguyễn Quốc Nhật Minh", "20235713", "minh.nqn235713"),
        ("  ĐỖ   đức  ", "20230001", "duc.d230001"),
    ],
)
def test_student_username_formula(full_name, mssv, username):
    from app.modules.users.hust import student_email, student_username

    assert student_username(full_name, mssv) == username
    assert student_email(username) == f"{username}@sis.hust.edu.vn"


def test_create_student_from_mssv(client, admin_headers):
    body = {
        "role": "student",
        "mssv": "20225751",
        "full_name": "Đặng Kim Ngân",
        "username": "bi.bo.qua",
        "email": "bi@bo.qua",
    }
    response = client.post(f"{API}/users", headers=admin_headers, json=body)
    assert response.status_code == 201, response.text
    created = response.json()
    assert (created["username"], created["email"]) == (
        "ngan.dk225751",
        "ngan.dk225751@sis.hust.edu.vn",
    )
    again = client.post(f"{API}/users", headers=admin_headers, json=body)
    assert again.status_code == 409


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"role": "student", "full_name": "Không MSSV"}, "Sinh viên phải có MSSV"),
        ({"role": "student", "mssv": "abc", "full_name": "A B"}, "MSSV phải gồm đúng 8 chữ số"),
        ({"role": "teacher", "full_name": "A B", "mssv": "20225751"}, "Chỉ sinh viên có MSSV"),
        ({"role": "teacher", "full_name": "A B"}, "Tên đăng nhập: bắt buộc"),
        ({"role": "teacher", "username": "gv.ab", "full_name": "A B"}, "Email: bắt buộc"),
    ],
)
def test_create_validation_messages(client, admin_headers, payload, message):
    response = client.post(f"{API}/users", headers=admin_headers, json=payload)
    assert response.status_code == 422
    assert message in response.json()["detail"][0]["msg"]


# --- CredentialMailer (SMTP giả) -------------------------------------------------------------


class _FakeSMTP:
    instances: list["_FakeSMTP"] = []
    fail_login = False
    drop_first_send = False

    def __init__(self, host, port, timeout):
        self.sent = []
        _FakeSMTP.instances.append(self)

    def starttls(self):
        pass

    def login(self, username, password):
        import smtplib

        if _FakeSMTP.fail_login:
            raise smtplib.SMTPAuthenticationError(535, b"BadCredentials")

    def send_message(self, message):
        import smtplib

        if _FakeSMTP.drop_first_send:
            _FakeSMTP.drop_first_send = False
            raise smtplib.SMTPServerDisconnected("closed")
        self.sent.append(message["To"])

    def quit(self):
        pass

    def close(self):
        pass


@pytest.fixture
def fake_smtp(monkeypatch):
    from app.core.config import settings
    from app.integrations import mailer

    _FakeSMTP.instances, _FakeSMTP.fail_login, _FakeSMTP.drop_first_send = [], False, False
    monkeypatch.setattr(mailer.smtplib, "SMTP", _FakeSMTP)
    monkeypatch.setattr(settings, "smtp_host", "smtp.test")
    monkeypatch.setattr(settings, "smtp_username", "bot@test.vn")
    return _FakeSMTP


def _mail(to="a@t.vn"):
    return {
        "to": to,
        "username": "sv1",
        "full_name": "A",
        "password": "x" * 12,
        "reason": "created",
    }


def test_mailer_reuses_one_connection_and_reconnects_once(fake_smtp):
    from app.integrations.mailer import CredentialMailer

    fake_smtp.drop_first_send = True
    with CredentialMailer() as mail:
        mail.send(**_mail("a@t.vn"))  # lần đầu bị ngắt -> kết nối lại
        mail.send(**_mail("b@t.vn"))
    assert len(fake_smtp.instances) == 2
    assert fake_smtp.instances[-1].sent == ["a@t.vn", "b@t.vn"]


def test_mailer_login_failure_and_missing_config(fake_smtp, monkeypatch):
    from app.core.config import settings
    from app.integrations.mailer import CredentialMailer, MailError, MailNotConfigured

    fake_smtp.fail_login = True
    with pytest.raises(MailError, match="từ chối đăng nhập"):
        CredentialMailer().__enter__()
    monkeypatch.setattr(settings, "smtp_host", "")
    with pytest.raises(MailNotConfigured):
        CredentialMailer().__enter__()
