"""DKMH-21: real Bearer sessions and simultaneous requests against one SQLite file."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app.main import app
from src.services.auth_service import AuthService, issue_token
from src.services.connection import DatabaseManager, seed_sample_data


def login(client, username, password="student123"):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def portal(tmp_path, monkeypatch):
    path = tmp_path / "portal.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(path))
    monkeypatch.delenv("CRMS_AUTO_SEED", raising=False)
    manager = DatabaseManager(path)
    manager.init_schema()
    seed_sample_data(manager)
    db = manager.get_connection()
    try:
        # Start with one available seat and no historical enrollments.
        db.execute("DELETE FROM enrollments")
        db.execute("UPDATE class_sections SET enrolled_count = 0, status = 'OPEN'")
        db.execute("UPDATE class_sections SET max_capacity = 1 WHERE id = 1")
        with TestClient(app) as client:
            admin = login(client, "admin", "admin123")
            student = login(client, "25s1020032")
            yield client, db, admin, student
    finally:
        db.close()


def race(*requests):
    barrier = Barrier(len(requests))

    def run(request):
        barrier.wait(timeout=10)
        return request().status_code

    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        return sorted(pool.map(run, requests))


def register(client, headers, section=1):
    return client.post("/api/registrations", headers=headers,
                       json={"student_id": 1, "section_id": section})


def enroll(client, headers, code="25S1020032", section="TIN101.01"):
    return client.post("/api/enrollments", headers=headers,
                       json={"student_id": code, "class_id": section})


def cancel(client, headers):
    return client.delete("/api/enrollments/1?student_id=1", headers=headers)


def check_counts(db):
    rows = db.execute("""
        SELECT cs.enrolled_count, cs.max_capacity, COUNT(e.id)
        FROM class_sections cs LEFT JOIN enrollments e
          ON e.section_id = cs.id AND e.status IN ('REGISTERED', 'ENROLLED')
        GROUP BY cs.id
    """).fetchall()
    for count, capacity, actual in rows:
        assert count == actual
        assert 0 <= count <= capacity
    return sum(row[0] for row in rows)


def test_real_admin_and_closed_window(portal):
    client, db, admin, student = portal
    url = "/api/admin/registration-window"
    assert client.get(url).status_code == 401
    assert client.put(url, headers=student, json={"is_open": False}).status_code == 403
    assert register(client, student).status_code == 201
    assert client.put(url, headers=admin, json={"is_open": False}).status_code == 200
    assert client.get(url, headers=admin).json()["is_open"] is False
    assert register(client, student, 5).status_code == 403
    assert enroll(client, student, section="TOAN101.01").status_code == 403
    assert cancel(client, student).status_code == 403
    assert check_counts(db) == 1
    assert client.put(url, headers=admin, json={"is_open": True}).status_code == 200
    assert cancel(client, student).status_code == 200
    assert check_counts(db) == 0


def test_ownership_and_token_lifecycle(portal):
    client, db, admin, student = portal
    body = {"student_id": "25S1020045", "class_id": "TIN101.01"}
    for url in ("/api/enrollments/validate", "/api/enrollments"):
        assert client.post(url, json=body).status_code == 401
        assert client.post(url, json=body, headers=student).status_code == 403
    assert client.delete("/api/enrollments/1?student_id=2", headers=student).status_code == 403
    assert client.get("/api/students/2/schedule-tuition", headers=student).status_code == 403
    assert client.get("/api/students").status_code == 401
    assert [s["id"] for s in client.get("/api/students", headers=student).json()] == [1]
    user = client.get("/api/auth/me", headers=student).json()
    expired = issue_token(user, ttl_seconds=-1)
    for token in ("invalid", expired, student["Authorization"].split()[1] + "!"):
        assert register(client, {"Authorization": f"Bearer {token}"}).status_code == 401
    db.execute("UPDATE users SET is_active=0 WHERE id=?", (user["id"],))
    assert register(client, student).status_code == 401
    assert client.post("/api/auth/login", json={
        "username": user["username"], "password": "student123"
    }).status_code == 401
    assert check_counts(db) == 0


def test_role_and_student_link_cannot_be_self_assigned(portal):
    client, db, admin, student = portal
    body = {"username": "new", "password": "pw", "full_name": "New"}
    for extra in ({"student_code": "25S1020032"}, {"role": "ADMIN"}, {"role": "ACADEMIC_AFFAIR"}):
        for headers in ({}, student):
            assert client.post("/api/auth/register", headers=headers, json=body | extra).status_code == 403
    assert db.execute("SELECT COUNT(*) FROM users WHERE username='new'").fetchone()[0] == 0


def test_report_access_uses_current_database_role(portal):
    client, db, admin, student = portal
    AuthService(db).register_user("office", "pw", "ACADEMIC_AFFAIR", "Office")
    office = login(client, "office", "pw")
    for suffix in ("report", "export?format=csv", "export?format=xlsx"):
        url = "/api/classes/TIN101.01/enrollments/" + suffix
        assert client.get(url).status_code == 401
        assert client.get(url, headers=student).status_code == 403
        assert client.get(url, headers=office).status_code == 200
        assert client.get(url, headers=admin).status_code == 200
    assert client.get("/api/admin/registration-window", headers=office).status_code == 403
    assert register(client, office).status_code == 403
    db.execute("UPDATE users SET role='STUDENT' WHERE username='office'")
    assert client.get(url, headers=office).status_code == 403


def test_last_seat_and_repeated_requests(portal):
    client, db, admin, student = portal
    other = login(client, "25s1020045")
    assert race(lambda: register(client, student),
                lambda: enroll(client, other, "25S1020045")) == [201, 409]
    assert check_counts(db) == 1
    assert db.execute("SELECT status FROM class_sections WHERE id=1").fetchone()[0] == "FULL"
    increased = client.patch("/api/admin/sections/1", headers=admin, json={"version": 1, "max_capacity": 2})
    assert increased.status_code == 200
    assert increased.json()["status"] == "OPEN"


def test_double_cancel_and_reenroll(portal):
    client, db, admin, student = portal
    db.execute("UPDATE class_sections SET max_capacity=2 WHERE id=1")
    assert race(lambda: register(client, student), lambda: register(client, student)) == [201, 409]
    assert enroll(client, login(client, "25s1020045"), "25S1020045").status_code == 201
    assert race(lambda: cancel(client, student), lambda: cancel(client, student)) == [200, 404]
    assert check_counts(db) == 1
    assert enroll(client, student).status_code == 201
    assert check_counts(db) == 2


@pytest.mark.parametrize("constraint", ["schedule", "credits", "course"])
def test_concurrent_registration_rules(portal, constraint):
    client, db, admin, student = portal
    if constraint == "schedule":
        db.execute("UPDATE class_sections SET day_of_week=2 WHERE id=5")
    elif constraint == "credits":
        db.execute("UPDATE courses SET credits=22 WHERE id=5")
    else:
        db.execute("UPDATE class_sections SET course_id=1 WHERE id=5")
    statuses = race(lambda: register(client, student),
                    lambda: enroll(client, student, section="TOAN101.01"))
    assert statuses == [201, 409 if constraint == "course" else 422]
    assert check_counts(db) == 1
    schedule = client.get("/api/students/1/schedule-tuition", headers=student).json()
    assert schedule["total_courses"] == 1
    assert schedule["total_credits"] <= 24


def test_parallel_login_failures_lock_account(portal):
    client, db, admin, student = portal

    def wrong_password():
        return client.post("/api/auth/login", json={"username": "25s1020032", "password": "wrong"})

    assert race(*([wrong_password] * 5)) == [401, 401, 401, 401, 423]
    assert db.execute("SELECT failed_attempts FROM users WHERE username='25s1020032'").fetchone()[0] == 5
    assert register(client, student).status_code == 401


def test_registration_races_with_capacity_change(portal):
    client, db, admin, student = portal
    db.execute("UPDATE class_sections SET max_capacity=2 WHERE id=1")
    assert register(client, student).status_code == 201
    other = login(client, "25s1020045")
    statuses = race(
        lambda: enroll(client, other, "25S1020045"),
        lambda: client.patch("/api/admin/sections/1", headers=admin, json={"version": 1, "max_capacity": 1}),
    )
    assert statuses in ([200, 409], [201, 400])
    assert check_counts(db) == (1 if 200 in statuses else 2)


def test_registration_races_with_cancellation_and_window_close(portal):
    client, db, admin, student = portal
    assert register(client, student).status_code == 201
    other = login(client, "25s1020045")
    statuses = race(lambda: cancel(client, student), lambda: enroll(client, other, "25S1020045"))
    assert statuses in ([200, 201], [200, 409])
    initial = check_counts(db)
    assert initial == (1 if 201 in statuses else 0)
    statuses = race(
        lambda: register(client, student, 5),
        lambda: client.put("/api/admin/registration-window", headers=admin, json={"is_open": False}),
    )
    assert statuses in ([200, 201], [200, 403])
    assert register(client, student, 5).status_code == 403
    assert check_counts(db) == initial + (201 in statuses)


def test_closed_section_and_rollback(portal):
    client, db, admin, student = portal
    db.execute("UPDATE class_sections SET status='CLOSED' WHERE id=1")
    assert enroll(client, student).status_code == 403
    db.execute("UPDATE class_sections SET status='OPEN' WHERE id=1")
    db.execute("""CREATE TRIGGER fail_insert BEFORE INSERT ON enrollments
                  BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="simulated failure"):
        register(client, student)
    assert check_counts(db) == 0


def test_admin_assigns_a_unique_student_link(portal):
    client, db, admin, student = portal
    db.execute("""INSERT INTO students (student_code, full_name, email, major, academic_year)
                  VALUES ('SV003', 'Test', 'sample@example.com', 'CNTT', 2)""")
    body = {"username": "new", "student_code": "SV003", "password": "pw", "full_name": "Test"}
    assert client.post("/api/auth/register", headers=admin, json=body).status_code == 201
    duplicate = client.post("/api/auth/register", headers=admin, json=body | {"username": "another"})
    assert duplicate.status_code == 409
    linked = login(client, "new", "pw")
    assert enroll(client, linked, "SV003").status_code == 201
    assert check_counts(db) == 1


def test_seed_keeps_rosters_consistent_and_preserves_cancellation(tmp_path):
    manager = DatabaseManager(tmp_path / "seed.db")
    manager.init_schema()
    seed_sample_data(manager)
    db = manager.get_connection()
    try:
        assert check_counts(db) == 1
        db.execute("UPDATE class_sections SET enrolled_count=20 WHERE id=1")
        db.execute("UPDATE enrollments SET status='CANCELLED' WHERE section_id=3")
        seed_sample_data(db)
        assert check_counts(db) == 0
        assert db.execute("SELECT status FROM class_sections WHERE id=3").fetchone()[0] == "OPEN"
    finally:
        db.close()
