"""US8 / DKMH-22: RBAC cho báo cáo lớp học phần, cột Email + Lớp sinh hoạt (AC8.1),
dữ liệu mẫu, migration và tính nhất quán khi đăng ký/hủy đồng thời."""

import csv
import io
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from app.main import app  # noqa: E402
from app.reporting import HEADERS  # noqa: E402
from src.services.auth_service import AuthService  # noqa: E402
from src.services.connection import DatabaseManager, ensure_schema_upgrades, seed_sample_data  # noqa: E402

CLASS = "TIN101.01"
URLS = {
    "report": f"/api/classes/{CLASS}/enrollments/report",
    "csv": f"/api/classes/{CLASS}/enrollments/export?format=csv",
    "xlsx": f"/api/classes/{CLASS}/enrollments/export?format=xlsx",
}
XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _login(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture
def portal(tmp_path, monkeypatch):
    path = tmp_path / "report.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(path))
    monkeypatch.delenv("CRMS_AUTO_SEED", raising=False)
    manager = DatabaseManager(path)
    manager.init_schema()
    seed_sample_data(manager)
    db = manager.get_connection()
    db.isolation_level = None  # autocommit: các request khác thấy ngay thay đổi
    try:
        db.execute("DELETE FROM enrollments")
        db.execute("UPDATE class_sections SET enrolled_count = 0, status = 'OPEN'")
        AuthService(db).register_user("office", "pw", "ACADEMIC_AFFAIR", "Phòng Đào tạo")
        with TestClient(app) as client:
            yield {
                "client": client,
                "db": db,
                "admin": _login(client, "admin", "admin123"),
                "office": _login(client, "office", "pw"),
                "student": _login(client, "25s1020032", "student123"),
                "student2": _login(client, "25s1020045", "student123"),
            }
    finally:
        db.close()


def _enroll(p, headers, code):
    return p["client"].post(
        "/api/enrollments", headers=headers, json={"student_id": code, "class_id": CLASS}
    )


# ---------------------------------------------------------------- RBAC
@pytest.mark.parametrize("kind", ["report", "csv", "xlsx"])
def test_missing_or_invalid_token_gets_401_without_data(portal, kind):
    c = portal["client"]
    assert _enroll(portal, portal["student"], "25S1020032").status_code == 201
    for headers in ({}, {"Authorization": "Bearer khong-hop-le"}, {"Authorization": "Basic abc"}):
        r = c.get(URLS[kind], headers=headers)
        assert r.status_code == 401
        _assert_no_student_data(r)


@pytest.mark.parametrize("kind", ["report", "csv", "xlsx"])
def test_student_gets_403_without_data(portal, kind):
    c = portal["client"]
    assert _enroll(portal, portal["student"], "25S1020032").status_code == 201
    r = c.get(URLS[kind], headers=portal["student"])
    assert r.status_code == 403
    _assert_no_student_data(r)


@pytest.mark.parametrize("who", ["admin", "office"])
@pytest.mark.parametrize("kind", ["report", "csv", "xlsx"])
def test_admin_and_academic_affair_allowed(portal, who, kind):
    r = portal["client"].get(URLS[kind], headers=portal[who])
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    if kind == "xlsx":
        assert r.headers["content-type"].startswith(XLSX_MEDIA)


def test_rbac_checked_before_unknown_class(portal):
    c = portal["client"]
    url = "/api/classes/KHONG_CO/enrollments/report"
    assert c.get(url).status_code == 401
    assert c.get(url, headers=portal["student"]).status_code == 403
    assert c.get(url, headers=portal["admin"]).status_code == 404


def _assert_no_student_data(response):
    body = response.content
    for leak in (b"25S1020032", b"25s1020032@hueuni.edu.vn", "Phan Văn Hào".encode(), b"students"):
        assert leak not in body
    assert not body.startswith(b"PK")  # không phải tệp xlsx
    assert b"\xef\xbb\xbf" not in body  # không phải CSV
    assert response.headers["content-type"].startswith("application/json")
    assert "content-disposition" not in response.headers


# ------------------------------------------------- AC8.1: Email + Lớp sinh hoạt
def test_json_csv_xlsx_have_same_columns_and_vietnamese_text(portal):
    c = portal["client"]
    assert _enroll(portal, portal["student"], "25S1020032").status_code == 201
    assert _enroll(portal, portal["student2"], "25S1020045").status_code == 201

    data = c.get(URLS["report"], headers=portal["office"]).json()
    assert data["total"] == 2 and data["capacity"] == 45
    assert data["fill_rate"] == pytest.approx(2 / 45, abs=1e-4)
    expected = [
        ("25S1020032", "Phan Văn Hào", "Sư phạm Tin học K25A", "25s1020032@hueuni.edu.vn"),
        ("25S1020045", "Nguyễn Thị Minh Anh", "Sư phạm Tin học K25B", "25s1020045@hueuni.edu.vn"),
    ]
    assert [(s["student_id"], s["full_name"], s["class_group"], s["email"]) for s in data["students"]] == expected
    assert [s["index"] for s in data["students"]] == [1, 2]
    assert all(s["registered_at"] for s in data["students"])

    csv_r = c.get(URLS["csv"], headers=portal["admin"])
    rows = list(csv.reader(io.StringIO(csv_r.content.decode("utf-8-sig"))))
    assert csv_r.content.startswith(b"\xef\xbb\xbf")
    assert tuple(rows[0]) == HEADERS
    assert [tuple(r[1:5]) for r in rows[1:]] == [
        (e[0], e[1], e[2], e[3]) for e in expected
    ]
    assert [r[0] for r in rows[1:]] == ["1", "2"] and all(r[5] for r in rows[1:])

    ws = load_workbook(io.BytesIO(c.get(URLS["xlsx"], headers=portal["admin"]).content)).active
    values = [[cell.value for cell in row] for row in ws.iter_rows()]
    start = next(i for i, r in enumerate(values) if r[0] == "STT")
    assert tuple(values[start]) == HEADERS
    assert [tuple(r[1:5]) for r in values[start + 1:start + 3]] == [
        (e[0], e[1], e[2], e[3]) for e in expected
    ]
    assert any(r[0] == "Sĩ số: 2/45" for r in values)


# ---------------------------------------------------- dữ liệu mẫu + migration
def test_sample_data_has_class_group_and_survives_reseed(tmp_path):
    manager = DatabaseManager(tmp_path / "s.db")
    manager.init_schema()
    seed_sample_data(manager)
    db = manager.get_connection()
    try:
        groups = dict(db.execute("SELECT student_code, class_group FROM students"))
        assert groups == {"25S1020032": "Sư phạm Tin học K25A", "25S1020045": "Sư phạm Tin học K25B"}

        # người dùng đăng ký thêm, hủy một đăng ký, sửa lớp sinh hoạt, rồi nạp lại nhiều lần
        db.execute("INSERT INTO enrollments (student_id, section_id, status) VALUES (1, 1, 'ENROLLED')")
        db.execute("UPDATE enrollments SET status = 'CANCELLED' WHERE section_id = 3")
        db.execute("UPDATE students SET class_group = 'Lớp mới' WHERE id = 1")
        db.commit()
        for _ in range(3):
            seed_sample_data(db)
        assert db.execute("SELECT class_group FROM students WHERE id = 1").fetchone()[0] == "Lớp mới"
        counts = dict(db.execute("SELECT section_code, enrolled_count FROM class_sections"))
        assert counts["TIN101.01"] == 1 and counts["TIN202.01"] == 0
        assert db.execute("SELECT status FROM class_sections WHERE section_code='TIN202.01'").fetchone()[0] == "OPEN"
        actual = db.execute(
            "SELECT COUNT(*) FROM enrollments WHERE section_id = 1 AND status IN ('ENROLLED','REGISTERED')"
        ).fetchone()[0]
        assert actual == counts["TIN101.01"]
    finally:
        db.close()


def test_stale_enrolled_count_is_reconciled_with_report(tmp_path, monkeypatch):
    """TIN101.01 từng hiển thị 20 người nhưng không có đăng ký nào: sau khi nạp lại, sĩ số và
    báo cáo cùng là 0 (cùng một tập đăng ký còn hiệu lực)."""
    path = tmp_path / "stale.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(path))
    manager = DatabaseManager(path)
    manager.init_schema()
    seed_sample_data(manager)
    db = manager.get_connection()
    try:
        db.execute("UPDATE class_sections SET enrolled_count = 20 WHERE section_code = ?", (CLASS,))
        db.commit()
        seed_sample_data(db)
        assert db.execute(
            "SELECT enrolled_count FROM class_sections WHERE section_code = ?", (CLASS,)
        ).fetchone()[0] == 0
    finally:
        db.close()
    with TestClient(app) as client:
        admin = _login(client, "admin", "admin123")
        report = client.get(URLS["report"], headers=admin).json()
        assert report["total"] == 0 and report["students"] == []


def test_legacy_database_without_class_group_is_upgraded(tmp_path):
    path = tmp_path / "legacy.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE students (
            id INTEGER PRIMARY KEY AUTOINCREMENT, student_code TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, major TEXT NOT NULL,
            academic_year INTEGER NOT NULL);
        INSERT INTO students (student_code, full_name, email, major, academic_year)
            VALUES ('25S1020032', 'Phan Văn Hào', 'h@x.vn', 'Tin', 2);
        """
    )
    ensure_schema_upgrades(conn)
    ensure_schema_upgrades(conn)  # chạy lại vẫn an toàn
    assert conn.execute("SELECT class_group FROM students").fetchone()[0] == ""
    conn.close()

    manager = DatabaseManager(path)
    manager.init_schema()
    seed_sample_data(manager)  # điền lớp sinh hoạt cho dữ liệu đã có
    db = manager.get_connection()
    try:
        assert db.execute(
            "SELECT class_group FROM students WHERE student_code = '25S1020032'"
        ).fetchone()[0] == "Sư phạm Tin học K25A"
    finally:
        db.close()


# ---------------------------------------------- nhất quán khi đăng ký/hủy đồng thời
def _check_report(data):
    ids = [s["student_id"] for s in data["students"]]
    assert len(ids) == len(set(ids)), "trùng dòng"
    assert data["total"] == len(ids)
    assert data["total"] <= data["capacity"]
    assert data["fill_rate"] == pytest.approx(data["total"] / data["capacity"], abs=1e-4)
    assert [s["index"] for s in data["students"]] == list(range(1, len(ids) + 1))


def test_reports_stay_consistent_during_concurrent_enroll_and_cancel(portal):
    c, db = portal["client"], portal["db"]
    stop = Event()
    barrier = Barrier(3)

    def churn(headers, code, student_pk):
        barrier.wait(timeout=10)
        for _ in range(15):
            _enroll(portal, headers, code)
            c.delete(f"/api/enrollments/1?student_id={student_pk}", headers=headers)

    def watch():
        barrier.wait(timeout=10)
        seen = 0
        while not stop.is_set() or seen < 5:
            _check_report(c.get(URLS["report"], headers=portal["admin"]).json())
            csv_rows = list(csv.reader(io.StringIO(
                c.get(URLS["csv"], headers=portal["office"]).content.decode("utf-8-sig"))))
            codes = [r[1] for r in csv_rows[1:]]
            assert len(codes) == len(set(codes))
            seen += 1

    with ThreadPoolExecutor(max_workers=3) as pool:
        w = pool.submit(watch)
        a = pool.submit(churn, portal["student"], "25S1020032", 1)
        b = pool.submit(churn, portal["student2"], "25S1020045", 2)
        a.result(), b.result()
        stop.set()
        w.result()

    # Tải lại sau khi hoàn tất và đối chiếu với danh sách lớp
    final = c.get(URLS["report"], headers=portal["admin"]).json()
    _check_report(final)
    active = [r[0] for r in db.execute(
        """SELECT s.student_code FROM enrollments e JOIN students s ON s.id = e.student_id
           JOIN class_sections cs ON cs.id = e.section_id
           WHERE cs.section_code = ? AND e.status IN ('ENROLLED', 'REGISTERED')
           ORDER BY s.student_code""", (CLASS,))]
    assert [s["student_id"] for s in final["students"]] == active
    stored = db.execute(
        "SELECT enrolled_count FROM class_sections WHERE section_code = ?", (CLASS,)
    ).fetchone()[0]
    assert stored == final["total"]


def test_cancelled_enrollment_is_excluded_and_reenroll_not_duplicated(portal):
    c = portal["client"]
    assert _enroll(portal, portal["student"], "25S1020032").status_code == 201
    assert c.delete("/api/enrollments/1?student_id=1", headers=portal["student"]).status_code == 200
    assert c.get(URLS["report"], headers=portal["admin"]).json()["total"] == 0
    assert _enroll(portal, portal["student"], "25S1020032").status_code == 201
    data = c.get(URLS["report"], headers=portal["admin"]).json()
    assert [s["student_id"] for s in data["students"]] == ["25S1020032"]
