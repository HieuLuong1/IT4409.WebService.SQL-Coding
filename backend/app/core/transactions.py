"""Ánh xạ lỗi CSDL sang lỗi HTTP một cách nhất quán cho các router dùng SQL thuần."""

from collections.abc import Callable

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session


class TransactionGuard:
    """Chạy một thao tác trên Session; khi lỗi thì rollback rồi báo lỗi HTTP phù hợp.

    - HTTPException do nghiệp vụ ném ra: rollback và ném lại nguyên vẹn.
    - IntegrityError: 409 với `conflict_message` nếu được cấu hình, nếu không coi như lỗi CSDL.
    - SQLAlchemyError khác: 503 với `unavailable_message`.

    Mỗi module tạo một guard với thông điệp riêng, dùng như hàm: `guard(db, lambda: ...)`.
    """

    def __init__(self, unavailable_message: str, *, conflict_message: str | None = None) -> None:
        self.unavailable_message = unavailable_message
        self.conflict_message = conflict_message

    def __call__[T](self, db: Session, action: Callable[[], T]) -> T:
        try:
            return action()
        except HTTPException:
            db.rollback()
            raise
        except IntegrityError as exc:
            db.rollback()
            if self.conflict_message is None:
                raise HTTPException(503, self.unavailable_message) from exc
            raise HTTPException(409, self.conflict_message) from exc
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(503, self.unavailable_message) from exc
