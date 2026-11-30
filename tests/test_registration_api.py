"""Integration & concurrency tests for US3 Atomic Registration FastAPI endpoint (DKMH-14)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import _open_sqlite_connection, app  # noqa: E402
from src.services.auth_service import AuthService  # noqa: E402
from src.services.registration_service import RegistrationService  # noqa: E402


@pytest.fixture
def reg_client(tmp_path, monkeypatch):
    db_file = tmp_path / "registration_test.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(db_file))

    conn = _open_sqlite_connection(str(db_file))
    RegistrationService(conn)
    AuthService(conn)
    cur = conn.cursor()

    for idx in range(1, 6):
        cur.execute(
            """
            INSERT INTO students (id, student_code, full_name, email, major, academic_year)
            VALUES (?, ?, ?, ?, 'CNTT', 2026)
            """,
            (idx, f"20T102000{idx}", f"Sinh Viên {idx}", f"sv{idx}@example.com"),
        )
        AuthService(conn).register_user(
            f"sv{idx}", "Pass123!", "STUDENT", f"Sinh Viên {idx}", f"20T102000{idx}"
        )

    AuthService(conn).register_user("admin", "Admin123!", "ADMIN", "Phòng Đào Tạo")

    cur.execute(
        """
        INSERT INTO courses (id, course_code, course_name, credits, department)
        VALUES
            (10, 'CS101', 'Nhập môn Lập trình', 3, 'Khoa CNTT'),
            (20, 'CS102', 'Cấu trúc dữ liệu', 3, 'Khoa CNTT')
        """
    )
    cur.execute(
        """
        INSERT INTO class_sections
            (id, section_code, course_id, semester, max_capacity, enrolled_count, day_of_week, start_period, end_period, room, lecturer)
        VALUES
            (101, 'CS101.01', 10, '2026_HK1', 2, 0, 2, 1, 3, 'A101', 'Thầy Long Tran'),
            (102, 'CS101.02', 10, '2026_HK1', 2, 0, 4, 4, 6, 'A102', 'Cô Mai')
        """
    )
    conn.commit()
    conn.close()

    with TestClient(app) as client:
        yield client, str(db_file)


def _login_token(client: TestClient, username: str, password: str) -> str:
    return client.post(
        "/api/auth/login", json={"username": username, "password": password}
    ).json()["access_token"]


def test_registration_api_success_duplicate_and_ownership(reg_client):
    client, db_file = reg_client

    # Unauthenticated blocked
    assert client.post("/api/registrations", json={"student_id": 1, "section_id": 101}).status_code == 401

    sv1_token = _login_token(client, "sv1", "Pass123!")

    # Student 1 cannot enroll for Student 2
    forbidden = client.post(
        "/api/registrations",
        json={"student_id": 2, "section_id": 101},
        headers={"Authorization": f"Bearer {sv1_token}"},
    )
    assert forbidden.status_code == 403

    # Valid registration succeeds
    ok = client.post(
        "/api/registrations",
        json={"student_id": 1, "section_id": 101},
        headers={"Authorization": f"Bearer {sv1_token}"},
    )
    assert ok.status_code == 201
    assert ok.json()["success"] is True

    # Duplicate course same semester returns 409
    dup = client.post(
        "/api/registrations",
        json={"student_id": 1, "section_id": 102},
        headers={"Authorization": f"Bearer {sv1_token}"},
    )
    assert dup.status_code == 409

    # Missing section returns 404
    admin_token = _login_token(client, "admin", "Admin123!")
    missing = client.post(
        "/api/registrations",
        json={"student_id": 1, "section_id": 9999},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert missing.status_code == 404

    conn = _open_sqlite_connection(db_file)
    count = conn.execute("SELECT enrolled_count FROM class_sections WHERE id = 101").fetchone()[0]
    conn.close()
    assert count == 1


def test_concurrent_registration_never_exceeds_capacity(reg_client):
    client, db_file = reg_client
    tokens = [_login_token(client, f"sv{i}", "Pass123!") for i in range(1, 6)]

    def attempt(idx: int) -> int:
        res = client.post(
            "/api/registrations",
            json={"student_id": idx, "section_id": 101},
            headers={"Authorization": f"Bearer {tokens[idx - 1]}"},
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        statuses = list(pool.map(attempt, range(1, 6)))

    assert statuses.count(201) == 2
    assert statuses.count(409) == 3

    conn = _open_sqlite_connection(db_file)
    count = conn.execute("SELECT enrolled_count FROM class_sections WHERE id = 101").fetchone()[0]
    conn.close()
    assert count == 2
