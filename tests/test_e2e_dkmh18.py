"""End-to-end tests for DKMH-18: Cancel (US5), Schedule & Tuition (US6), and Web UI."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from src.services.connection import DatabaseManager, seed_sample_data


@pytest.fixture
def e2e_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "e2e_dkmh18.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(db_file))
    manager = DatabaseManager(db_file)
    manager.init_schema()
    seed_sample_data(manager)
    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"username": "25s1020032", "password": "student123"})
        assert login.status_code == 200
        client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        yield client


def test_web_ui_served_at_root(e2e_client: TestClient):
    res = e2e_client.get("/")
    assert res.status_code == 200
    assert "HỆ THỐNG QUẢN LÝ VÀ ĐĂNG KÝ HỌC PHẦN" in res.text


def test_e2e_register_schedule_tuition_and_cancel(e2e_client: TestClient):
    # 1. Lấy danh sách sinh viên và lớp học phần từ API thật
    students = e2e_client.get("/api/students").json()
    assert len(students) >= 1
    student_id = students[0]["id"]
    student_code = students[0]["student_code"]

    sections_payload = e2e_client.get("/api/sections").json()
    sections = sections_payload["items"] if isinstance(sections_payload, dict) else sections_payload
    open_section = next(s for s in sections if s.get("status") == "OPEN")
    section_id = open_section.get("section_id") or open_section["id"]
    section_code = open_section["section_code"]
    initial_enrolled = open_section["enrolled_count"]

    # 2. Đăng ký học phần
    reg_res = e2e_client.post(
        "/api/enrollments",
        json={"student_id": student_code, "class_id": section_code},
    )
    assert reg_res.status_code in (200, 201)

    # 3. Kiểm tra TKB & Học phí (US6)
    st_res = e2e_client.get(f"/api/students/{student_id}/schedule-tuition")
    assert st_res.status_code == 200
    summary = st_res.json()
    assert summary["total_courses"] >= 1
    assert summary["total_credits"] >= open_section["credits"]
    assert summary["estimated_tuition"] == summary["total_credits"] * summary["tuition_per_credit"]
    assert any(item["section_id"] == section_id for item in summary["items"])

    # 4. Hủy đăng ký học phần (US5)
    cancel_res = e2e_client.delete(
        f"/api/enrollments/{section_id}",
        params={"student_id": student_id},
    )
    assert cancel_res.status_code == 200
    cancel_data = cancel_res.json()
    assert cancel_data["success"] is True
    assert cancel_data["enrolled_count"] == initial_enrolled

    # 5. Xác nhận TKB & Học phí đã cập nhật sau khi hủy
    st_after = e2e_client.get(f"/api/students/{student_id}/schedule-tuition").json()
    assert not any(item["section_id"] == section_id for item in st_after["items"])


def test_cancel_nonexistent_enrollment_returns_404(e2e_client: TestClient):
    res = e2e_client.delete("/api/enrollments/99999", params={"student_id": 1})
    assert res.status_code == 404


def test_schedule_tuition_unknown_student_returns_404(e2e_client: TestClient):
    login = e2e_client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    res = e2e_client.get("/api/students/99999/schedule-tuition", headers={
        "Authorization": "Bearer " + login.json()["access_token"]
    })
    assert res.status_code == 404
