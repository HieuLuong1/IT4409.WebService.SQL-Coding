"""Operator commands for physical practice DBs. Never writes to Supabase."""

import argparse
import re
from pathlib import Path

from fastapi import HTTPException

from app.sandbox import runner
from app.sandbox.samples import SAMPLE_DIRECTORY, load_sample, require_local


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Check PostgreSQL practice server connection")
    commands.add_parser(
        "seed-samples", help="Prepare local sample DBs, never overwrite existing DBs"
    )
    load = commands.add_parser("load-sample", help="Load a named SQL fixture into local Docker")
    load.add_argument("name")
    create = commands.add_parser(
        "create-template", help="Create a physical template, never overwrite"
    )
    create.add_argument("name")
    create.add_argument("--ddl", type=Path)
    create.add_argument("--seed", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "check":
            with runner.operation("qx_server_check") as admin:
                admin.execute("SELECT 1")
            print("PostgreSQL thực hành: kết nối thành công.")
        elif args.command == "seed-samples":
            require_local()
            for path in sorted(SAMPLE_DIRECTORY.glob("*.ddl.sql")):
                print(load_sample(path.name.removesuffix(".ddl.sql")))
            print("Không ghi hay thay đổi Supabase.")
        elif args.command == "load-sample":
            print(load_sample(args.name))
        else:
            if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", args.name):
                parser.error("Tên DB cần chữ thường/số/gạch dưới, tối đa 63 ký tự.")
            runner.create_template(
                args.name,
                args.ddl.read_text() if args.ddl else "",
                args.seed.read_text() if args.seed else "",
            )
            print(f"Đã tạo DB vật lý {args.name}; không thay đổi Supabase.")
    except OSError as exc:
        parser.exit(1, f"Không đọc được file mẫu hợp lệ: {exc}\n")
    except HTTPException as exc:
        parser.exit(1, f"{exc.detail}\n")


if __name__ == "__main__":
    main()
