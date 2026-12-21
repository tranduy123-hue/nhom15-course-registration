"""Sprint 3: RBAC, đồng bộ lịch, xung đột phiên bản, xóa mềm và race trên app.main:app."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app.main import app
from src.services.connection import DatabaseManager


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRMS_DB_PATH", str(tmp_path / "s3.db"))
    monkeypatch.setenv("CRMS_AUTO_SEED", "1")
    with TestClient(app) as client:
        def auth(user, password):
            res = client.post("/api/auth/login", json={"username": user, "password": password})
            return {"Authorization": f"Bearer {res.json()['access_token']}"}
        yield client, auth("admin", "admin123"), auth, DatabaseManager(tmp_path / "s3.db")


def race(*calls):
    gate = Barrier(len(calls))
    def run(call):
        gate.wait()
        return call().status_code
    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


def register(client, headers, code):
    return client.post("/api/enrollments", headers=headers, json={"student_id": "25S1020045", "class_id": code})


def new_section(client, admin, code, **extra):
    body = {"course_id": 5, "section_code": code, "max_capacity": 5, "day": "Thứ 5",
            "start": 8, "end": 9, "room": "A1", "lecturer": "GV", **extra}
    return client.post("/api/admin/sections", headers=admin, json=body)


def test_admin_routes_reject_other_roles(env):
    client, _, auth, _ = env
    calls = [("GET", "/api/admin/sections"), ("POST", "/api/admin/sections"),
             ("PUT", "/api/admin/sections/1"), ("DELETE", "/api/admin/sections/1?version=1"),
             ("GET", "/api/admin/registration-window"), ("PUT", "/api/admin/registration-window")]
    for headers, expected in [({}, 401), (auth("giaovu", "giaovu123"), 403),
                              (auth("25s1020032", "student123"), 403)]:
        for method, url in calls:
            assert client.request(method, url, headers=headers, json={}).status_code == expected


def test_schedule_change_syncs_timetable_and_conflicts(env):
    client, admin, auth, _ = env
    student = auth("25s1020045", "student123")
    assert register(client, student, "TIN101.01").status_code == 201
    res = client.put("/api/admin/sections/1", headers=admin, json={"version": 1, "day": "5", "start": 7, "end": 9})
    assert res.json()["schedule"] == "Thứ 5 (Tiết 7-9)"
    assert (res.json()["day_of_week"], res.json()["start_period"], res.json()["end_period"]) == (5, 7, 9)
    items = client.get("/api/students/2/schedule-tuition", headers=student).json()["items"]
    moved = next(i for i in items if i["section_code"] == "TIN101.01")
    assert (moved["day_of_week"], moved["start_period"], moved["end_period"]) == (5, 7, 9)
    assert new_section(client, admin, "TOAN101.02").status_code == 201
    assert register(client, student, "TOAN101.02").status_code == 422
    assert new_section(client, admin, "TOAN101.02").status_code == 409


def test_two_admins_cannot_silently_overwrite(env):
    client, admin, _, _ = env
    edit = lambda room: client.put("/api/admin/sections/1", headers=admin, json={"version": 1, "room": room})
    assert sorted(race(lambda: edit("X1"), lambda: edit("X2"))) == [200, 409]
    assert client.delete("/api/admin/sections/1?version=1", headers=admin).status_code == 409


def test_delete_keeps_history_and_survives_reseed(env):
    client, admin, auth, db = env
    student = auth("25s1020045", "student123")
    url = "/api/admin/sections/3?version=1"
    assert client.delete(url, headers=admin).status_code == 409
    assert client.delete("/api/enrollments/3?student_id=2", headers=student).status_code == 200
    assert client.delete(url, headers=admin).status_code == 200
    assert register(client, student, "TIN202.01").status_code == 403
    with TestClient(app):  # khởi động lại, nạp seed lần nữa
        pass
    assert 3 not in [s["section_id"] for s in client.get("/api/admin/sections", headers=admin).json()]
    conn = db.get_connection()
    assert conn.execute("SELECT status FROM enrollments WHERE section_id=3").fetchone()[0] == "CANCELLED"
    conn.close()


@pytest.mark.parametrize("attempt", range(5))
def test_delete_vs_register_race(env, attempt):
    client, admin, auth, db = env
    student = auth("25s1020045", "student123")
    statuses = race(lambda: client.delete("/api/admin/sections/1?version=1", headers=admin),
                    lambda: register(client, student, "TIN101.01"))
    assert statuses in ([200, 403], [409, 201])
    conn = db.get_connection()
    row = conn.execute("SELECT status, enrolled_count FROM class_sections WHERE id=1").fetchone()
    active = conn.execute("SELECT COUNT(*) FROM enrollments WHERE section_id=1 AND status='ENROLLED'").fetchone()[0]
    conn.close()
    assert row["enrolled_count"] == active == (0 if row["status"] == "CANCELLED" else 1)
