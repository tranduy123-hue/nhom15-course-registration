"""Integration tests for the unified FastAPI + SQLite + Web UI runtime (DKMH-17)."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import _open_sqlite_connection, app  # noqa: E402
from src.services.connection import DatabaseManager, seed_sample_data  # noqa: E402


@pytest.fixture
def unified_client(tmp_path, monkeypatch):
    db_file = tmp_path / "unified.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(db_file))
    monkeypatch.setenv("CRMS_AUTO_SEED", "1")
    with TestClient(app) as client:
        yield client, str(db_file)


def test_web_ui_and_health_mounted_on_main_app(unified_client):
    client, _ = unified_client

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    home = client.get("/")
    assert home.status_code == 200
    assert "HỆ THỐNG QUẢN LÝ VÀ ĐĂNG KÝ HỌC PHẦN" in home.text

    css = client.get("/css/styles.css")
    assert css.status_code == 200


def test_seeded_accounts_can_login_and_query_courses_on_same_app(unified_client):
    client, _ = unified_client

    admin_login = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert admin_login.status_code == 200
    assert admin_login.json()["user"]["role"] == "ADMIN"

    sv_login = client.post(
        "/api/auth/login",
        json={"username": "25s1020032", "password": "student123"},
    )
    assert sv_login.status_code == 200
    assert sv_login.json()["user"]["student_code"] == "25S1020032"

    courses = client.get("/api/courses", params={"keyword": "cấu trúc"})
    assert courses.status_code == 200
    assert [c["course_code"] for c in courses.json()] == ["TIN201"]

    sections = client.get("/api/sections", params={"semester": "2026-1"})
    assert sections.status_code == 200
    assert len(sections.json()) == 5


def test_registrations_enforces_prerequisites_schedule_conflicts_and_persists(unified_client):
    client, db_file = unified_client

    # Seeded student 2 (25S1020045) has NO academic_records; TIN201 requires TIN101
    sv2_token = client.post(
        "/api/auth/login",
        json={"username": "25s1020045", "password": "student123"},
    ).json()["access_token"]

    missing_prereq = client.post(
        "/api/registrations",
        json={"student_id": 2, "section_id": 2},  # TIN201.01
        headers={"Authorization": f"Bearer {sv2_token}"},
    )
    assert missing_prereq.status_code == 422
    assert missing_prereq.json()["detail"]["violations"][0]["code"] == "PREREQUISITE_NOT_MET"

    # Seeded student 1 (25S1020032) passed TIN101 -> can register TIN201.01 (section 2)
    sv1_token = client.post(
        "/api/auth/login",
        json={"username": "25s1020032", "password": "student123"},
    ).json()["access_token"]

    ok = client.post(
        "/api/registrations",
        json={"student_id": 1, "section_id": 2},
        headers={"Authorization": f"Bearer {sv1_token}"},
    )
    assert ok.status_code == 201
    assert ok.json()["success"] is True

    # Add an overlapping section on day=3, periods 5-6 (overlaps TIN201.01 periods 4-6)
    conn = _open_sqlite_connection(db_file)
    conn.execute(
        """
        INSERT INTO class_sections
            (id, section_code, course_id, semester, max_capacity, enrolled_count,
             day_of_week, start_period, end_period, schedule, room, lecturer, status)
        VALUES
            (99, 'TOAN101.99', 5, '2026-1', 30, 0, 3, 5, 6, 'Thứ 3 (Tiết 5-6)', 'C302', 'TS. Test', 'OPEN')
        """
    )
    conn.commit()
    conn.close()

    conflict = client.post(
        "/api/registrations",
        json={"student_id": 1, "section_id": 99},
        headers={"Authorization": f"Bearer {sv1_token}"},
    )
    assert conflict.status_code == 422
    assert conflict.json()["detail"]["violations"][0]["code"] == "SCHEDULE_CONFLICT"


def test_seed_sample_data_is_idempotent_with_schema_ddl(tmp_path):
    manager = DatabaseManager(tmp_path / "manual_seed.db")
    manager.init_schema()
    seed_sample_data(manager)
    seed_sample_data(manager)
    conn = manager.get_connection()
    try:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 4
        assert conn.execute("SELECT COUNT(*) FROM class_sections").fetchone()[0] == 5
    finally:
        conn.close()
