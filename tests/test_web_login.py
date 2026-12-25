"""Đăng nhập trên giao diện web (SSR): trước đây gọi nhầm ``authenticate_user`` nên trả 500."""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from src.services.connection import DatabaseManager, seed_sample_data  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "web_login.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(path))
    manager = DatabaseManager(path)
    manager.init_schema()
    seed_sample_data(manager)
    with TestClient(app) as c:
        yield c


def _login(client, username, password):
    return client.post(
        "/web/login", data={"username": username, "password": password}, follow_redirects=False
    )


def test_admin_login_sets_cookie_and_opens_portal(client):
    r = _login(client, "admin", "admin123")
    assert r.status_code == 303
    assert "dkmh_token" in r.headers.get("set-cookie", "")
    page = client.get("/")
    assert page.status_code == 200 and "admin (ADMIN)" in page.text


def test_student_login_works(client):
    assert _login(client, "25s1020032", "student123").status_code == 303


@pytest.mark.parametrize("username,password", [("admin", "sai-mat-khau"), ("khong-ton-tai", "x")])
def test_bad_credentials_redirect_with_error_not_500(client, username, password):
    r = _login(client, username, password)
    assert r.status_code == 303
    assert "err=" in r.headers["location"]
    assert "set-cookie" not in r.headers
