"""Gửi email thông tin đăng nhập (SMTP).

Mật khẩu được sinh trên máy chủ và gửi thẳng vào email riêng của người dùng, trước khi lưu
bản hash: Admin không bao giờ nhìn thấy mật khẩu. Thư phải được SMTP nhận thì tài khoản / mật
khẩu mới được ghi vào CSDL (gửi lỗi thì huỷ). Không ghi mật khẩu vào log.
"""

import logging
import smtplib
from email.message import EmailMessage
from typing import Literal, Self

from app.core.config import settings

logger = logging.getLogger("queryx.mail")

Reason = Literal["created", "reset", "forgot"]


class MailError(Exception):
    """Không gửi được thư; message là câu tiếng Việt hiển thị cho Admin."""


class MailNotConfigured(MailError):
    """Chưa khai báo SMTP_* trong cấu hình."""


def build_message(
    *, to: str, username: str, full_name: str | None, password: str, reason: Reason
) -> EmailMessage:
    greeting = f"Chào {full_name}," if full_name else "Chào bạn,"
    action = {
        "created": "Tài khoản QueryX của bạn đã được tạo.",
        "reset": "Mật khẩu tài khoản QueryX của bạn vừa được cấp lại.",
        "forgot": "Mật khẩu tài khoản QueryX của bạn đã được đặt lại theo yêu cầu quên mật khẩu.",
    }[reason]
    message = EmailMessage()
    message["Subject"] = (
        "[QueryX] Thông tin đăng nhập tài khoản mới"
        if reason == "created"
        else "[QueryX] Mật khẩu mới cho tài khoản của bạn"
    )
    message["From"] = settings.smtp_from or settings.smtp_username
    message["To"] = to
    message.set_content(
        f"""{greeting}

{action}

  Trang đăng nhập: {settings.frontend_url.rstrip("/")}/login
  Tên đăng nhập:   {username}
  Mật khẩu:        {password}

Vui lòng đăng nhập và đổi mật khẩu ngay. Không chia sẻ email này cho người khác.
Nếu bạn không yêu cầu, hãy liên hệ Quản trị viên.

QueryX · SoICT · Đại học Bách khoa Hà Nội
"""
    )
    return message


class CredentialMailer:
    """Một kết nối SMTP dùng cho một hoặc nhiều thư (tạo theo danh sách).

    Kết nối + đăng nhập ngay khi vào `with`: sai cấu hình thì báo lỗi trước khi tạo tài khoản
    nào. Máy chủ ngắt giữa chừng thì kết nối lại một lần."""

    def __init__(self) -> None:
        self._smtp: smtplib.SMTP | None = None

    def __enter__(self) -> Self:
        if not settings.smtp_configured:
            raise MailNotConfigured(
                "Máy chủ chưa cấu hình gửi email (SMTP) nên chưa thể gửi mật khẩu cho người dùng"
            )
        self._smtp = self._connect()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._close()

    def _connect(self) -> smtplib.SMTP:
        try:
            smtp = smtplib.SMTP(
                settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds
            )
            try:
                if settings.smtp_starttls:
                    smtp.starttls()
                if settings.smtp_username:
                    smtp.login(settings.smtp_username, settings.smtp_password)
            except BaseException:
                smtp.close()
                raise
        except smtplib.SMTPAuthenticationError as exc:
            self._log_failure("login", exc)
            raise MailError(
                "Máy chủ email từ chối đăng nhập: kiểm tra SMTP_USERNAME / SMTP_PASSWORD"
            ) from None
        except (OSError, smtplib.SMTPException) as exc:
            self._log_failure("connect", exc)
            raise MailError("Không kết nối được máy chủ email (SMTP)") from None
        return smtp

    def _close(self) -> None:
        if self._smtp is not None:
            try:
                self._smtp.quit()
            except (OSError, smtplib.SMTPException):
                self._smtp.close()
            self._smtp = None

    def send(
        self, *, to: str, username: str, full_name: str | None, password: str, reason: Reason
    ) -> None:
        """Gửi thư; lỗi -> MailError (người gọi huỷ thao tác tương ứng)."""
        message = build_message(
            to=to, username=username, full_name=full_name, password=password, reason=reason
        )
        for attempt in (1, 2):
            try:
                if self._smtp is None:
                    self._smtp = self._connect()
                self._smtp.send_message(message)
                break
            except smtplib.SMTPRecipientsRefused as exc:
                self._log_failure("send", exc, username)
                raise MailError(f"Máy chủ email từ chối địa chỉ {to}") from None
            except (smtplib.SMTPServerDisconnected, OSError) as exc:
                self._smtp = None
                if attempt == 2:
                    self._log_failure("send", exc, username)
                    raise MailError("Mất kết nối tới máy chủ email") from None
            except smtplib.SMTPException as exc:
                self._log_failure("send", exc, username)
                raise MailError("Máy chủ email không nhận thư") from None
        logger.info(
            "Credential email sent",
            extra={"event": "mail.credentials_sent", "target_username": username, "result": reason},
        )

    @staticmethod
    def _log_failure(stage: str, exc: Exception, username: str | None = None) -> None:
        logger.warning(
            "Credential email failed",
            extra={
                "event": "mail.credentials_failed",
                "target_username": username,
                "result": f"{stage}: {type(exc).__name__}",
            },
        )
