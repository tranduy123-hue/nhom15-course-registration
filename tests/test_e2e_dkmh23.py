"""End-to-end tests for DKMH-23: Fixed HTML tabs, real Web Login, Print TKB, and E2E flow."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from src.services.connection import DatabaseManager, seed_sample_data


@pytest.fixture
def e2e_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "e2e_dkmh23.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(db_file))
    manager = DatabaseManager(db_file)
    manager.init_schema()
    seed_sample_data(manager)
    with TestClient(app) as client:
        yield client


def test_web_ui_html_has_no_nested_tab_buttons_and_has_auth_portal(e2e_client: TestClient):
    res = e2e_client.get("/")
    assert res.status_code == 200
    html = res.text
    assert 'id="auth-portal"' in html
    assert 'id="app-shell"' in html
    assert 'id="btn-logout"' in html

    # Đảm bảo button Thời khóa biểu được đóng trước button Quản trị (Admin)
    timetable_btn = re.search(
        r'<button[^>]*data-tab="timetable"[^>]*>.*?</button>',
        html,
        flags=re.DOTALL,
    )
    assert timetable_btn is not None
    assert 'id="tab-btn-admin"' not in timetable_btn.group(0)


def test_e2e_real_login_and_registration_flow(e2e_client: TestClient):
    # 1. Đăng ký tài khoản sinh viên mới
    reg_user = e2e_client.post(
        "/api/auth/register",
        json={
            "username": "sv_dkmh23",
            "password": "Password123!",
            "full_name": "Sinh viên DKMH23",
            "role": "STUDENT",
        },
    )
    assert reg_user.status_code in (200, 201)

    # 2. Đăng nhập lấy Bearer token thật
    login_res = e2e_client.post(
        "/api/auth/login",
        json={"username": "sv_dkmh23", "password": "Password123!"},
    )
    assert login_res.status_code == 200
    login_data = login_res.json()
    token = login_data["access_token"]
    assert token
    assert login_data["user"]["username"] == "sv_dkmh23"

    # 3. Kiểm tra /api/auth/me với Bearer token
    me_res = e2e_client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "sv_dkmh23"
