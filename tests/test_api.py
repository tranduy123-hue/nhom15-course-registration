"""Test API end-to-end trên SQLite thật (US4 + US8). Tự bỏ qua nếu chưa cài fastapi/httpx."""

import io
import sqlite3

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from app.main import _open_sqlite_connection, app  # noqa: E402
from src.services.auth_service import AuthService  # noqa: E402
from src.services.connection import SCHEMA_DDL  # noqa: E402
from src.services.registration_service import RegistrationService  # noqa: E402
from tests.sqlite_seed import add_course, add_enrollment, add_section, seed_sample  # noqa: E402


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    """File SQLite tạm cho từng test, dựng giống cách API thật dựng (get_db):
    bảng của RegistrationService + 2 bảng bổ sung (prerequisites, academic_records)."""
    path = tmp_path / "api_test.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(path))
    conn = _open_sqlite_connection(str(path))
    RegistrationService(conn)
    conn.executescript(SCHEMA_DDL)
    seed_sample(conn, active_status="ENROLLED")
    conn.close()
    return path


@pytest.fixture
def client(db_path):
    with TestClient(app) as client:
        _login_admin(client, db_path)
        yield client


def _login_admin(client, path):
    conn = _open_sqlite_connection(str(path))
    try:
        AuthService(conn).register_user("admin", "test-password", "ADMIN", "Admin")
    finally:
        conn.close()
    response = client.post("/api/auth/login", json={"username": "admin", "password": "test-password"})
    assert response.status_code == 200
    client.headers["Authorization"] = "Bearer " + response.json()["access_token"]


@pytest.fixture
def db(db_path):
    conn = _open_sqlite_connection(str(db_path))
    yield conn
    conn.close()


def test_validate_ok(client):
    r = client.post("/api/enrollments/validate", json={"student_id": "SV003", "class_id": "INT301-01"})
    assert r.status_code == 200 and r.json() == {"ok": True, "violations": []}


def test_validate_reports_prerequisite_and_schedule_conflict(client, db):
    add_enrollment(db, "SV002", "MAT101-01", status="ENROLLED")
    r = client.post("/api/enrollments/validate", json={"student_id": "SV002", "class_id": "INT201-01"})
    assert r.status_code == 200 and r.json()["ok"] is False
    assert {v["code"] for v in r.json()["violations"]} == {"PREREQUISITE_NOT_MET", "SCHEDULE_CONFLICT"}


def test_validate_credit_limit_exceeded(client, db):
    add_course(db, "BIG", 21)
    add_section(db, "BIG-01", "BIG", day=6, start_period=1, end_period=3)
    add_enrollment(db, "SV003", "BIG-01", status="ENROLLED")
    r = client.post("/api/enrollments/validate", json={"student_id": "SV003", "class_id": "INT301-01"})
    assert [v["code"] for v in r.json()["violations"]] == ["CREDIT_LIMIT_EXCEEDED"]


def test_validate_does_not_write(client, db):
    before = db.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0]
    client.post("/api/enrollments/validate", json={"student_id": "SV003", "class_id": "INT301-01"})
    assert db.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0] == before


def test_enroll_rejected_missing_prerequisite(client):
    r = client.post("/api/enrollments", json={"student_id": "SV002", "class_id": "INT201-01"})
    assert r.status_code == 422
    assert r.json()["detail"]["violations"][0]["code"] == "PREREQUISITE_NOT_MET"


def test_enroll_success_then_duplicate(client):
    body = {"student_id": "SV003", "class_id": "INT301-01"}
    assert client.post("/api/enrollments", json=body).status_code == 201
    again = client.post("/api/enrollments", json=body)
    assert again.status_code == 422
    assert again.json()["detail"]["violations"][0]["code"] == "ALREADY_REGISTERED"


def test_enroll_is_persisted_and_visible_in_report(client, db):
    r = client.post("/api/enrollments", json={"student_id": "SV003", "class_id": "INT301-01"})
    assert r.status_code == 201 and r.json()["status"] == "registered"
    assert db.execute(
        "SELECT enrolled_count FROM class_sections WHERE section_code = 'INT301-01'"
    ).fetchone()[0] == 1

    report = client.get("/api/classes/INT301-01/enrollments/report").json()
    assert report["total"] == 1 and report["students"][0]["student_id"] == "SV003"


def test_enroll_full_class_409(client, db):
    db.execute(
        "UPDATE class_sections SET max_capacity = 1, enrolled_count = 1 WHERE section_code = 'MAT101-01'"
    )
    db.commit()
    r = client.post("/api/enrollments", json={"student_id": "SV002", "class_id": "MAT101-01"})
    assert r.status_code == 409


def test_enroll_unknown_student_404(client):
    r = client.post("/api/enrollments", json={"student_id": "X", "class_id": "INT201-01"})
    assert r.status_code == 404


def test_report_json(client):
    r = client.get("/api/classes/INT201-01/enrollments/report")
    assert r.status_code == 200
    assert r.json()["total"] == 2
    first = r.json()["students"][0]
    assert first["registered_at"] == "2026-11-20T16:00:00"
    # AC8.1: có Lớp sinh hoạt và Email
    assert first["email"] == "sv001@example.com" and first["class_group"] == "CNTT-K24A"
    assert r.headers["cache-control"] == "no-store"


def test_export_csv_and_xlsx(client):
    csv_r = client.get("/api/classes/INT201-01/enrollments/export?format=csv")
    assert csv_r.status_code == 200
    assert "attachment" in csv_r.headers["content-disposition"]
    text = csv_r.content.decode("utf-8-sig")
    assert "SV001" in text and "sv001@example.com" in text and "CNTT-K24A" in text
    assert text.splitlines()[0] == "STT,Mã SV,Họ tên,Lớp sinh hoạt,Email,Ngày giờ đăng ký"
    assert csv_r.headers["cache-control"] == "no-store"

    x_r = client.get("/api/classes/INT201-01/enrollments/export?format=xlsx")
    assert x_r.status_code == 200
    ws = load_workbook(io.BytesIO(x_r.content)).active
    assert ws.max_row >= 6
    assert "sv001@example.com" in [c.value for row in ws.iter_rows() for c in row]


def test_export_invalid_format_422(client):
    assert client.get("/api/classes/INT201-01/enrollments/export?format=pdf").status_code == 422


def test_export_unknown_class_404(client):
    assert client.get("/api/classes/NOPE/enrollments/export").status_code == 404


def test_api_works_on_empty_database(tmp_path, monkeypatch):
    """DB mới tinh: API tự bổ sung bảng còn thiếu, trả 404 (không phải 500)."""
    monkeypatch.setenv("CRMS_DB_PATH", str(tmp_path / "empty.db"))
    c = TestClient(app)
    _login_admin(c, tmp_path / "empty.db")
    r = c.post("/api/enrollments/validate", json={"student_id": "SV001", "class_id": "INT201-01"})
    assert r.status_code == 404
    assert sqlite3.connect(str(tmp_path / "empty.db")).execute(
        "SELECT name FROM sqlite_master WHERE name IN ('prerequisites', 'academic_records')"
    ).fetchall()
