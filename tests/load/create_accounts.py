"""Tạo 40 sinh viên test, không SMTP; chạy bằng Python của backend."""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT / 'backend')
sys.path.insert(0, str(ROOT / 'backend'))

from sqlalchemy import func, select
from app.core.database import SessionLocal
from app.core.security import generate_password, verify_password
from app.modules.users.models import Role, User
from app.modules.users.schemas import UserCreate
from app.modules.users.service import _add_user

output = ROOT / 'tests/load/accounts.json'
if output.exists():
    accounts = json.loads(output.read_text())
    expected = [f'load.student{i:02d}' for i in range(1, 41)]
    if [a.get('username') for a in accounts] != expected or len({a.get('password') for a in accounts}) != 1:
        raise SystemExit('accounts.json đã tồn tại với cấu hình khác; không ghi đè.')
    password = accounts[0]['password']
    if not password or password.startswith('REPLACE_'):
        raise SystemExit('accounts.json còn mật khẩu mẫu; hãy đổi tên file mẫu trước khi tạo.')
else:
    password = generate_password(20)
    accounts = [{'username': f'load.student{i:02d}', 'password': password} for i in range(1, 41)]

with SessionLocal() as db:
    created = 0
    for i, account in enumerate(accounts, 1):
        user = db.scalar(select(User).where(func.lower(User.username) == account['username']))
        if user:
            if user.role != Role.STUDENT or not verify_password(password, user.password_hash)[0]:
                raise SystemExit('Có username đã tồn tại với vai trò/mật khẩu khác; hủy, không thay tài khoản cũ.')
            continue
        _add_user(db, UserCreate(username=account['username'], role=Role.STUDENT,
                                full_name=f'Sinh viên test {i:02d}', major='Kiểm thử tải'), password)
        created += 1
    db.flush()
    # Lưu bí mật trước commit để luôn giữ được mật khẩu nếu kết nối bị ngắt lúc commit.
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(accounts, f, ensure_ascii=False, indent=2)
        f.write('\n')
    os.chmod(output, 0o600)
    db.commit()
print(f'Đã tạo {created} tài khoản; đủ 40 tài khoản test. Mật khẩu chung lưu trong tests/load/accounts.json.')
