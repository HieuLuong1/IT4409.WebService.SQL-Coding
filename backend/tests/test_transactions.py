"""TransactionGuard: ánh xạ lỗi CSDL sang HTTP và luôn rollback khi lỗi."""

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.transactions import TransactionGuard


class FakeSession:
    def __init__(self):
        self.rollbacks = 0

    def rollback(self):
        self.rollbacks += 1


def fail(exc):
    def action():
        raise exc

    return action


def test_success_returns_result_without_rollback():
    db = FakeSession()
    assert TransactionGuard("down")(db, lambda: 42) == 42
    assert db.rollbacks == 0


def test_http_exception_is_reraised_unchanged():
    db = FakeSession()
    original = HTTPException(403, "cấm")
    with pytest.raises(HTTPException) as caught:
        TransactionGuard("down")(db, fail(original))
    assert caught.value is original and db.rollbacks == 1


@pytest.mark.parametrize(
    ("conflict", "status", "detail"), [("trùng", 409, "trùng"), (None, 503, "down")]
)
def test_integrity_error_maps_to_conflict_or_unavailable(conflict, status, detail):
    db = FakeSession()
    guard = TransactionGuard("down", conflict_message=conflict)
    with pytest.raises(HTTPException) as caught:
        guard(db, fail(IntegrityError("INSERT", {}, Exception("dup"))))
    assert (caught.value.status_code, caught.value.detail) == (status, detail)
    assert db.rollbacks == 1


def test_other_database_errors_map_to_503():
    db = FakeSession()
    with pytest.raises(HTTPException) as caught:
        TransactionGuard("down", conflict_message="trùng")(
            db, fail(OperationalError("SELECT", {}, Exception("lost")))
        )
    assert (caught.value.status_code, caught.value.detail) == (503, "down")
    assert db.rollbacks == 1
