"""Lệnh quản trị chạy từ terminal (trong thư mục backend/).

    uv run python -m app.cli create-admin                      # hỏi từng thông tin
    uv run python -m app.cli create-admin --username admin --email admin@hust.edu.vn

Mật khẩu luôn được nhập ẩn (không truyền qua tham số để không lưu trong lịch sử shell).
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


def create_admin(args: argparse.Namespace) -> int:
    username = args.username or input("Username: ")
    email = args.email or input("Email: ")
    full_name = args.full_name or input("Họ tên (có thể bỏ trống): ") or None
    password = getpass.getpass("Mật khẩu (≥ 8 ký tự): ")
    if password != getpass.getpass("Nhập lại mật khẩu: "):
        print("Mật khẩu nhập lại không khớp.", file=sys.stderr)
        return 1

    try:
        data = UserCreate(
            username=username, email=email, role=Role.ADMIN, password=password, full_name=full_name
        )
    except ValidationError as exc:
        print(f"Dữ liệu không hợp lệ:\n{exc}", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        try:
            user, _ = service.create_user(db, data, must_change_password=False)
        except HTTPException as exc:
            print(f"Không tạo được tài khoản: {exc.detail}", file=sys.stderr)
            return 1
    print(f"Đã tạo admin '{user.username}' (id={user.id}).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    admin = commands.add_parser("create-admin", help="Tạo tài khoản Admin")
    admin.add_argument("--username")
    admin.add_argument("--email")
    admin.add_argument("--full-name")
    admin.set_defaults(handler=create_admin)

    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
