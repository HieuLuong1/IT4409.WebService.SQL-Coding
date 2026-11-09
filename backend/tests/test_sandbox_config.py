"""Practice server settings must work outside localhost without dropping TLS options."""

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.sandbox.runner import admin_options


def test_shared_server_password_and_tls(monkeypatch):
    monkeypatch.setattr(
        settings,
        "sandbox_admin_database_url",
        "postgresql://server_admin@practice.internal:5440/postgres?sslmode=verify-full&sslrootcert=/ca.pem",
    )
    monkeypatch.setattr(settings, "sandbox_admin_password", "test-only-password")
    options = admin_options()
    assert options["host"] == "practice.internal"
    assert options["port"] == 5440
    assert options["user"] == "server_admin"
    assert options["password"] == "test-only-password"
    assert options["sslmode"] == "verify-full"
    assert options["sslrootcert"] == "/ca.pem"


def test_admin_url_password_takes_precedence(monkeypatch):
    monkeypatch.setattr(
        settings, "sandbox_admin_database_url", "postgresql://admin:url-secret@db/postgres"
    )
    monkeypatch.setattr(settings, "sandbox_admin_password", "other-secret")
    assert admin_options()["password"] == "url-secret"


def test_remote_runner_url_is_not_silently_used_as_admin(monkeypatch):
    monkeypatch.setattr(settings, "sandbox_admin_database_url", "")
    monkeypatch.setattr(settings, "sandbox_database_url", "postgresql://runner@remote/postgres")
    with pytest.raises(HTTPException) as exc:
        admin_options()
    assert exc.value.status_code == 503
