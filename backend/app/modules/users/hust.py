"""Quy tắc đặt tên tài khoản sinh viên giống Microsoft Teams / email HUST.

    Đặng Kim Ngân, MSSV 20225751  ->  ngan.dk225751  ->  ngan.dk225751@sis.hust.edu.vn

tên (chữ cuối của họ tên) . chữ cái đầu của họ và tên đệm + 6 số cuối MSSV, bỏ dấu, chữ thường.
Khớp dữ liệu có sẵn: Lương Quý Hiếu -> hieu.lq235711, Nguyễn Quốc Nhật Minh -> minh.nqn235713.
"""

import re
import unicodedata

STUDENT_EMAIL_DOMAIN = "sis.hust.edu.vn"
MSSV_PATTERN = re.compile(r"^\d{8}$")


def _ascii_words(full_name: str) -> list[str]:
    """Bỏ dấu tiếng Việt (kể cả đ/Đ), chữ thường, chỉ giữ a-z."""
    text = unicodedata.normalize("NFD", full_name.replace("đ", "d").replace("Đ", "D"))
    text = "".join(char for char in text if not unicodedata.combining(char)).lower()
    words = (re.sub(r"[^a-z]", "", word) for word in text.split())
    return [word for word in words if word]


def student_username(full_name: str, mssv: str) -> str:
    """Sinh tên đăng nhập. ValueError nếu MSSV không đủ 8 chữ số hoặc họ tên không có chữ."""
    mssv = mssv.strip()
    if not MSSV_PATTERN.fullmatch(mssv):
        raise ValueError("MSSV phải gồm đúng 8 chữ số")
    words = _ascii_words(full_name)
    if not words:
        raise ValueError("Họ tên không hợp lệ để tạo tên đăng nhập")
    given, others = words[-1], words[:-1]
    return f"{given}.{''.join(word[0] for word in others)}{mssv[-6:]}"


def student_email(username: str) -> str:
    return f"{username}@{STUDENT_EMAIL_DOMAIN}"
