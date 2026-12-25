"""Tab Báo cáo lớp học phần trên giao diện web Python SSR (US8, DKMH-22)."""

import csv
import io

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from app.main import app  # noqa: E402
from app.reporting import HEADERS  # noqa: E402
from src.services.auth_service import AuthService  # noqa: E402
from src.services.connection import DatabaseManager, seed_sample_data  # noqa: E402

CLASS = "TIN101.01"
EXPORT = "/web/report/export?class_id={cls}&format={fmt}"


@pytest.fixture
def env(tmp_path, monkeypatch):
    path = tmp_path / "web_report.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(path))
    manager = DatabaseManager(path)
    manager.init_schema()
    seed_sample_data(manager)
    db = manager.get_connection()
    db.isolation_level = None
    db.execute("DELETE FROM enrollments")
    # TIN101.01: 2 sinh viên (1 đã hủy không được tính); TIN202.01: 1 sinh viên khác
    db.execute("INSERT INTO enrollments (student_id, section_id, status) VALUES (1, 1, 'ENROLLED')")
    db.execute("INSERT INTO enrollments (student_id, section_id, status) VALUES (2, 1, 'CANCELLED')")
    sec2 = db.execute("SELECT id FROM class_sections WHERE section_code = 'TIN202.01'").fetchone()[0]
    db.execute(f"INSERT INTO enrollments (student_id, section_id, status) VALUES (2, {sec2}, 'ENROLLED')")
    db.execute(
        "UPDATE class_sections SET enrolled_count = (SELECT COUNT(*) FROM enrollments e "
        "WHERE e.section_id = class_sections.id AND e.status IN ('ENROLLED','REGISTERED'))"
    )
    AuthService(db).register_user("office", "pw", "ACADEMIC_AFFAIR", "Phòng Đào tạo")
    clients = {}

    def client_for(username=None, password=None):
        c = TestClient(app)
        if username:
            r = c.post("/web/login", data={"username": username, "password": password}, follow_redirects=False)
            assert r.status_code == 303
        clients[len(clients)] = c
        return c

    try:
        yield client_for
    finally:
        db.close()


# Dữ liệu riêng của báo cáo (Email, Lớp sinh hoạt). Mã SV/họ tên không dùng ở đây vì bộ chọn
# sinh viên có sẵn của cổng đăng ký đã liệt kê chúng.
def _table(html: str) -> str:
    """Chỉ phần bảng báo cáo (bộ chọn sinh viên của cổng đăng ký cũng liệt kê mã SV)."""
    start = html.find("report-table")
    return html[start : html.find("</table>", start)] if start != -1 else ""


LEAKS = ("25s1020032@hueuni.edu.vn", "25s1020045@hueuni.edu.vn", "Sư phạm Tin học K25A", "Sư phạm Tin học K25B")


@pytest.mark.parametrize("user,pw", [("admin", "admin123"), ("office", "pw")])
def test_admin_and_academic_affair_see_report_tab(env, user, pw):
    c = env(user, pw)
    home = c.get("/?tab=info")
    assert "tab=report" in home.text and "Báo cáo lớp học phần" in home.text
    page = c.get(f"/?tab=report&class_id={CLASS}")
    assert page.status_code == 200
    assert "<script" not in page.text.lower()
    assert "Sĩ số: <strong>1/45</strong>" in page.text
    assert "Tỷ lệ lấp đầy: <strong>2.2%</strong>" in page.text
    for expected in ("STT", "Mã SV", "Họ tên", "Lớp sinh hoạt", "Email", "Ngày giờ đăng ký",
                     "25S1020032", "Phan Văn Hào", "Sư phạm Tin học K25A", "25s1020032@hueuni.edu.vn"):
        assert expected in page.text
    assert "25S1020045" not in _table(page.text)  # đăng ký đã hủy bị loại
    assert "format=csv" in page.text and "format=xlsx" in page.text


def test_switching_class_shows_only_selected_class(env):
    c = env("admin", "admin123")
    a = c.get(f"/?tab=report&class_id={CLASS}").text
    b = c.get("/?tab=report&class_id=TIN202.01").text
    assert "25S1020032" in _table(a) and "25S1020045" not in _table(a)
    assert "25S1020045" in _table(b) and "25S1020032" not in _table(b)


def test_default_class_is_first_section(env):
    page = env("admin", "admin123").get("/?tab=report")
    assert page.status_code == 200 and "data-testid=\"fill-rate\"" in page.text


def test_unknown_class_shows_error_without_data(env):
    page = env("admin", "admin123").get("/?tab=report&class_id=KHONG_CO")
    assert "Không tìm thấy lớp học phần" in page.text
    assert not any(x in page.text for x in LEAKS)


def test_student_gets_403_and_no_tab_or_data(env):
    c = env("25s1020032", "student123")
    assert "tab=report" not in c.get("/?tab=info").text
    page = c.get(f"/?tab=report&class_id={CLASS}")
    assert page.status_code == 403
    assert not any(x in page.text for x in LEAKS) and "format=csv" not in page.text


def test_logged_out_report_tab_shows_login_only(env):
    page = env().get(f"/?tab=report&class_id={CLASS}")
    assert not any(x in page.text for x in LEAKS) and "format=csv" not in page.text


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_export_denied_for_anonymous_invalid_and_student(env, fmt):
    url = EXPORT.format(cls=CLASS, fmt=fmt)
    anon, student, bad = env(), env("25s1020032", "student123"), env()
    bad.cookies.set("dkmh_token", "token.khong.hop-le")
    for client, code in ((anon, 401), (bad, 401), (student, 403)):
        r = client.get(url)
        assert r.status_code == code
        assert r.headers["content-type"].startswith("application/json")
        assert "content-disposition" not in r.headers
        assert not r.content.startswith(b"PK") and b"\xef\xbb\xbf" not in r.content
        assert not any(x.encode() in r.content for x in LEAKS)


@pytest.mark.parametrize("user,pw", [("admin", "admin123"), ("office", "pw")])
def test_export_csv_and_xlsx_have_ac8_1_columns(env, user, pw):
    c = env(user, pw)
    r = c.get(EXPORT.format(cls=CLASS, fmt="csv"))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert "lop_TIN101_01.csv" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert tuple(rows[0]) == HEADERS
    assert rows[1][:5] == ["1", "25S1020032", "Phan Văn Hào", "Sư phạm Tin học K25A", "25s1020032@hueuni.edu.vn"]
    assert len(rows) == 2

    x = c.get(EXPORT.format(cls=CLASS, fmt="xlsx"))
    assert x.status_code == 200
    values = [[cell.value for cell in row] for row in load_workbook(io.BytesIO(x.content)).active.iter_rows()]
    start = next(i for i, row in enumerate(values) if row[0] == "STT")
    assert tuple(values[start]) == HEADERS
    assert values[start + 1][1:5] == ["25S1020032", "Phan Văn Hào", "Sư phạm Tin học K25A", "25s1020032@hueuni.edu.vn"]


def test_export_unknown_class_is_404_after_rbac(env):
    url = EXPORT.format(cls="KHONG_CO", fmt="csv")
    assert env().get(url).status_code == 401
    assert env("25s1020032", "student123").get(url).status_code == 403
    assert env("admin", "admin123").get(url).status_code == 404


def test_report_reconciles_with_class_list_count(env):
    c = env("admin", "admin123")
    page = c.get(f"/?tab=report&class_id={CLASS}").text
    assert "Khớp danh sách lớp (sĩ số 1)" in page and "reconcile-warn" not in page


def test_report_warns_when_class_list_count_is_stale(env):
    """Sĩ số lệch (ví dụ danh sách lớp hiện 20 nhưng chỉ có 1 đăng ký còn hiệu lực):
    báo cáo vẫn tính từ đăng ký còn hiệu lực và cảnh báo sự lệch."""
    import sqlite3, os

    conn = sqlite3.connect(os.environ["CRMS_DB_PATH"])
    conn.execute("UPDATE class_sections SET enrolled_count = 20 WHERE section_code = ?", (CLASS,))
    conn.commit()
    conn.close()
    page = env("admin", "admin123").get(f"/?tab=report&class_id={CLASS}").text
    assert "Sĩ số: <strong>1/45</strong>" in page
    assert "Sĩ số trên danh sách lớp (20) khác báo cáo (1)" in page
