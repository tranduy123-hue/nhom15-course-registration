"""End-to-end tests for DKMH-23: 100% Python + HTML + CSS SSR (zero JS)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator
import pytest
from fastapi.testclient import TestClient

from app.main import app
from src.services.connection import DatabaseManager, seed_sample_data

@pytest.fixture
def e2e_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    db_file = tmp_path / "e2e_dkmh23_ssr.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(db_file))
    manager = DatabaseManager(db_file)
    manager.init_schema()
    seed_sample_data(manager)
    with TestClient(app) as client:
        yield client


def test_web_ui_renders_html_without_javascript(e2e_client: TestClient):
    res = e2e_client.get("/")
    assert res.status_code == 200
    assert "HỆ THỐNG QUẢN LÝ VÀ ĐĂNG KÝ HỌC PHẦN" in res.text
    assert "<script>" not in res.text.lower()


def test_e2e_ssr_register_login_enroll_timetable_cancel(e2e_client: TestClient):
    # 1. Đăng ký tài khoản mới qua form HTML (set cookie dkmh_token)
    reg_res = e2e_client.post(
        "/web/register",
        data={
            "full_name": "Sinh viên SSR",
            "username": "sv_ssr_23",
            "password": "Password123!",
        },
        follow_redirects=True,
    )
    assert reg_res.status_code == 200
    assert "Thông tin đăng ký học phần" in reg_res.text
    assert "<script" not in reg_res.text.lower()

    # Tài khoản tự đăng ký chưa gắn hồ sơ sinh viên nên không được đăng ký thay SV #1 (RBAC).
    denied = e2e_client.post("/web/enroll", data={"student_id": 1, "section_id": 1}, follow_redirects=True)
    assert "Đăng ký học phần thành công." not in denied.text
    # Đăng nhập bằng sinh viên mẫu (gắn với hồ sơ #1) để chạy tiếp luồng đăng ký.
    e2e_client.post("/web/logout")
    e2e_client.post("/web/login", data={"username": "25s1020032", "password": "student123"})

    # 2. Mở tab Đăng ký học phần và đăng ký 1 lớp
    reg_tab = e2e_client.get("/?tab=register")
    assert reg_tab.status_code == 200
    assert "Đăng ký học phần" in reg_tab.text

    enroll_res = e2e_client.post(
        "/web/enroll",
        data={"student_id": 1, "section_id": 1},
        follow_redirects=True,
    )
    assert enroll_res.status_code == 200
    assert "Đăng ký học phần thành công." in enroll_res.text

    # 3. Kiểm tra Thời khóa biểu
    tt_res = e2e_client.get("/?tab=timetable&student_id=1&week=1")
    assert tt_res.status_code == 200
    assert "Buổi sáng" in tt_res.text
    assert "Buổi chiều" in tt_res.text
    assert "Buổi tối" in tt_res.text

    # 4. Hủy đăng ký
    cancel_res = e2e_client.post(
        "/web/cancel",
        data={"student_id": 1, "section_id": 1},
        follow_redirects=True,
    )
    assert cancel_res.status_code == 200

    # 5. Đăng xuất
    logout_res = e2e_client.post("/web/logout", follow_redirects=True)
    assert logout_res.status_code == 200
    assert "HỆ THỐNG QUẢN LÝ VÀ ĐĂNG KÝ HỌC PHẦN" in logout_res.text
