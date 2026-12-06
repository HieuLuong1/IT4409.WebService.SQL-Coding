"""Host configuration without starting services or changing any application data."""

import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def launcher(monkeypatch, tmp_path):
    path = Path(__file__).resolve().parents[2] / "scripts" / "dev.py"
    spec = importlib.util.spec_from_file_location("queryx_dev_launcher", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "BACKEND", tmp_path)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.delenv("__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS", raising=False)
    (tmp_path / ".env").write_text(
        'CORS_ORIGINS="http://existing.example.test:5173" # retain this origin\n'
    )
    return module


def test_host_preserves_origins_and_uses_same_origin_api(launcher, monkeypatch):
    monkeypatch.setenv("VITE_API_BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS", "previous.example.test")
    before = (launcher.BACKEND / ".env").read_text()
    backend, frontend = launcher.host_environments(
        [
            "http://192.168.1.121:5173",
            "https://demo.example.test/",
        ]
    )
    assert backend["CORS_ORIGINS"].split(",") == [
        "http://existing.example.test:5173",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://192.168.1.121:5173",
        "https://demo.example.test",
    ]
    assert frontend["VITE_API_BASE_URL"] == ""
    assert frontend["__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS"].split(",") == [
        "previous.example.test",
        "192.168.1.121",
        "demo.example.test",
    ]
    assert (launcher.BACKEND / ".env").read_text() == before


def test_host_uses_environment_origin_override(launcher, monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://configured.example.test")
    backend, _ = launcher.host_environments(["http://192.168.1.121:5173"])
    assert "https://configured.example.test" in backend["CORS_ORIGINS"].split(",")
    assert "http://existing.example.test:5173" not in backend["CORS_ORIGINS"].split(",")


@pytest.mark.parametrize(
    "origin",
    [
        "https://",
        "https://example.test/api",
        "https://example.test/?token=secret",
        "https://example.test/#section",
        "ftp://example.test",
        "https://*.example.test",
        "https://user:password@example.test",
        "https://example.test:99999",
    ],
)
def test_host_rejects_invalid_or_wildcard_origins(launcher, origin):
    with pytest.raises(ValueError):
        launcher.normalize_origin(origin)


@pytest.mark.parametrize("address", ["127.0.0.1", "0.0.0.0", "169.254.1.1", "224.0.0.1", "wrong"])
def test_host_rejects_invalid_lan_address(launcher, address):
    with pytest.raises(RuntimeError):
        launcher.lan_addresses(address)


def test_host_accepts_explicit_lan_address(launcher):
    assert launcher.lan_addresses("192.168.1.121") == ["192.168.1.121"]


def test_tunnel_extracts_only_generated_https_hostname(launcher):
    assert (
        launcher.tunnel_origin("Visit: https://quiet-river-demo.trycloudflare.com |")
        == "https://quiet-river-demo.trycloudflare.com"
    )
    assert launcher.tunnel_origin("https://developers.cloudflare.com/tunnel") is None
    assert launcher.tunnel_origin("http://quiet-river.trycloudflare.com") is None
