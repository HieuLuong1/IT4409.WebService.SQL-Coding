import httpx

from app.integrations import google_drive


class FakeResponse:
    def __init__(self, status, content):
        self.status_code = status
        self.content = content


def test_drive_pdf_downloads_and_caches(client, monkeypatch, tmp_path):
    monkeypatch.setattr(google_drive.pdf_cache, "cache_dir", tmp_path)
    calls = []

    def fake_get(url, params, follow_redirects, timeout):
        calls.append((url, params))
        return FakeResponse(200, b"%PDF-1.7 demo")

    monkeypatch.setattr(httpx, "get", fake_get)
    url = "/api/v1/lectures/drive/file/1i9UPBky7Pjvpvv_BYZvEny68XiUcicEl.pdf"
    first = client.get(url)
    assert first.status_code == 200
    assert first.headers["content-type"] == "application/pdf"
    assert first.content.startswith(b"%PDF")
    assert "id=1i9UPBky7Pjvpvv_BYZvEny68XiUcicEl" in calls[0][0]
    assert client.get(url).status_code == 200
    assert len(calls) == 1  # lần 2 lấy từ cache


def test_drive_pdf_not_shared(client, monkeypatch, tmp_path):
    monkeypatch.setattr(google_drive.pdf_cache, "cache_dir", tmp_path)
    monkeypatch.setattr(httpx, "get", lambda *a, **k: FakeResponse(200, b"<html>login</html>"))
    r = client.get("/api/v1/lectures/drive/file/1i9UPBky7Pjvpvv_BYZvEny68XiUcicEl.pdf")
    assert r.status_code == 404
    assert "chia sẻ" in r.json()["detail"]


def test_drive_pdf_rejects_bad_input(client):
    assert client.get("/api/v1/lectures/drive/other/1i9UPBky7Pjvpvv_BYZ.pdf").status_code == 404
    assert client.get("/api/v1/lectures/drive/file/abc.pdf").status_code == 404
