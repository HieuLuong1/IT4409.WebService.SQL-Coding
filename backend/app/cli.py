"""Lệnh quản trị chạy từ terminal (trong thư mục backend/).

    uv run python -m app.cli create-admin --username admin   # tạo tài khoản Admin mới
    uv run python -m app.cli set-password oanh.nguyen        # đặt mật khẩu cho tài khoản có sẵn

Mật khẩu trong backend/sql/mockdata.sql chỉ là chuỗi tượng trưng, nên muốn đăng nhập bằng tài
khoản mẫu thì dùng set-password. Mật khẩu luôn được nhập ẩn (không truyền qua tham số).
"""

import argparse
import getpass
import sys

from fastapi import HTTPException
from pydantic import ValidationError

import app.models  # noqa: F401 — nạp đủ model để quan hệ giữa các bảng được khai báo
from app.core.database import SessionLocal
from app.modules.users import service
from app.modules.users.models import Role
from app.modules.users.schemas import UserCreate


def _ask_password() -> str | None:
    password = getpass.getpass("Mật khẩu (≥ 8 ký tự): ")
    if password != getpass.getpass("Nhập lại mật khẩu: "):
        print("Mật khẩu nhập lại không khớp.", file=sys.stderr)
        return None
    if len(password) < 8:
        print("Mật khẩu phải có ít nhất 8 ký tự.", file=sys.stderr)
        return None
    return password


def create_admin(args: argparse.Namespace) -> int:
    username = args.username or input("Tên đăng nhập: ")
    password = _ask_password()
    if password is None:
        return 1
    try:
        data = UserCreate(username=username, role=Role.ADMIN, password=password)
    except ValidationError as exc:
        print(f"Dữ liệu không hợp lệ:\n{exc}", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        try:
            user, _ = service.create_user(db, data)
        except HTTPException as exc:
            print(f"Không tạo được tài khoản: {exc.detail}", file=sys.stderr)
            return 1
    print(f"Đã tạo admin '{user.username}' (user_id={user.user_id}).")
    return 0


def set_password(args: argparse.Namespace) -> int:
    with SessionLocal() as db:
        user = service.get_by_username(db, args.username)
        if user is None:
            print(f"Không có tài khoản '{args.username}'.", file=sys.stderr)
            return 1
        password = _ask_password()
        if password is None:
            return 1
        service.set_password(db, user, password)
        print(f"Đã đặt mật khẩu cho '{user.username}' ({user.role_record.role_name}).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    admin = commands.add_parser("create-admin", help="Tạo tài khoản Admin")
    admin.add_argument("--username")
    admin.set_defaults(handler=create_admin)

    reset = commands.add_parser("set-password", help="Đặt mật khẩu cho tài khoản có sẵn")
    reset.add_argument("username")
    reset.set_defaults(handler=set_password)

    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
