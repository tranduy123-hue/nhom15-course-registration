#!/usr/bin/env python3
"""Áp dụng bản vá Sprint 2 (US8) cho repo nhom15-course-registration.

Chạy từ THƯ MỤC GỐC của repo (nơi có thư mục app/, src/, tests/, web/):

    python apply_sprint2_backend.py

Script làm 5 việc:
  1. Thêm trường `email` vào Student và đọc email từ bảng students (SQLite).
  2. Thêm cột Email vào ReportRow, báo cáo JSON, file CSV/XLSX (đổi tiêu đề cột theo AC8.1).
  3. Chỉ cho ADMIN / ACADEMIC_AFFAIR xem và xuất báo cáo (dùng get_current_user + AuthService.authorize).
  4. Sửa tests/test_api.py (client tự đăng nhập ADMIN) và tests/test_reporting.py cho khớp.
  5. Tạo tests/test_report_rbac.py (test phân quyền, email, hồi quy các route US1-US8).

An toàn: script kiểm tra TẤT CẢ chỗ cần sửa trước. Nếu có chỗ không khớp, nó dừng và
KHÔNG ghi gì. Muốn hoàn tác sau khi chạy:  git checkout -- app tests && rm tests/test_report_rbac.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path.cwd()


class PatchError(Exception):
    pass


def load(rel: str):
    path = ROOT / rel
    if not path.exists():
        raise PatchError(
            f"Không thấy file {rel}. Bạn đang đứng đúng thư mục gốc của repo chưa?"
        )
    raw = path.read_bytes().decode("utf-8")
    return path, raw.replace("\r\n", "\n"), "\r\n" in raw


def sub1(text: str, pattern: str, repl: str, label: str, flags: int = 0) -> str:
    """Thay đúng 1 chỗ khớp; khác 1 chỗ thì báo lỗi."""
    new, n = re.subn(pattern, lambda _m: repl, text, flags=flags)
    if n != 1:
        raise PatchError(f"{label}: tìm thấy {n} chỗ khớp (cần đúng 1)")
    return new


def sub1_keep(text: str, pattern: str, fn, label: str, flags: int = 0) -> str:
    """Như sub1 nhưng cho phép dùng lại nội dung đã khớp (fn nhận match)."""
    new, n = re.subn(pattern, fn, text, flags=flags)
    if n != 1:
        raise PatchError(f"{label}: tìm thấy {n} chỗ khớp (cần đúng 1)")
    return new


# ---------------------------------------------------------------- models.py
def patch_models(text: str):
    if re.search(r"^\s+email: str", text, re.M):
        return text, "app/models.py: đã có email, bỏ qua"
    text = sub1_keep(
        text,
        r"(    completed_courses: frozenset\[str\] = frozenset\(\)[^\n]*\n)",
        lambda m: m.group(1) + '    email: str = ""  # email sinh viên (US8, AC8.1)\n',
        "models.py: thêm email vào Student",
    )
    return text, "app/models.py: thêm Student.email"


# ---------------------------------------------------------- repository.py
def patch_repository(text: str):
    if 'row["email"]' in text:
        return text, "app/repository.py: đã đọc email, bỏ qua"
    old_sql = "SELECT id, student_code, full_name FROM students WHERE student_code = ?"
    if text.count(old_sql) != 1:
        raise PatchError(
            f"repository.py: không tìm đúng 1 câu SQL get_student (thấy {text.count(old_sql)})"
        )
    text = text.replace(
        old_sql, "SELECT id, student_code, full_name, email FROM students WHERE student_code = ?"
    )
    text = sub1(
        text,
        r'return Student\(\s*row\["student_code"\], row\["full_name"\], '
        r'frozenset\(r\["course_code"\] for r in passed\)\s*\)',
        'return Student(\n'
        '            row["student_code"],\n'
        '            row["full_name"],\n'
        '            frozenset(r["course_code"] for r in passed),\n'
        '            row["email"] or "",\n'
        '        )',
        "repository.py: trả về Student kèm email",
    )
    return text, "app/repository.py: SQLiteRepository.get_student đọc email"


# ------------------------------------------------------------ reporting.py
def patch_reporting(text: str):
    if re.search(r"^    email: str$", text, re.M):
        return text, "app/reporting.py: đã có email, bỏ qua"
    text = sub1(
        text,
        r'(?m)^HEADERS = \(.*\)$',
        'HEADERS = ("STT", "Mã SV", "Họ tên", "Email", "Ngày giờ ĐK")',
        "reporting.py: tiêu đề cột (AC8.1)",
    )
    text = sub1(
        text,
        r"    full_name: str\n    registered_at: datetime",
        "    full_name: str\n    email: str\n    registered_at: datetime",
        "reporting.py: ReportRow.email",
    )
    text = sub1(
        text,
        r"rows = tuple\(\n\s+ReportRow\(i, e\.student_id, repo\.get_student\(e\.student_id\)\.full_name, "
        r"e\.registered_at\)\n\s+for i, e in enumerate\(enrollments, start=1\)\n\s+\)",
        "rows = tuple(\n"
        "        ReportRow(i, e.student_id, student.full_name, student.email, e.registered_at)\n"
        "        for i, e in enumerate(enrollments, start=1)\n"
        "        for student in (repo.get_student(e.student_id),)\n"
        "    )",
        "reporting.py: build_report lấy email",
    )
    text = sub1_keep(
        text,
        r"(        _safe_cell\(row\.full_name\),\n)",
        lambda m: m.group(1) + "        _safe_cell(row.email),\n",
        "reporting.py: _row_values thêm email",
    )
    note = "app/reporting.py: thêm cột Email, đổi tiêu đề theo AC8.1"
    new, n = re.subn(r"enumerate\(\(6, 14, 28, 20\), start=1\)", "enumerate((6, 14, 28, 32, 20), start=1)", text)
    if n == 1:
        text = new
    else:
        note += " (CHƯA chỉnh độ rộng cột XLSX: không thấy dòng độ rộng cũ)"
    return text, note


# ----------------------------------------------------------------- main.py
HELPER = '''REPORT_ROLES = ["ADMIN", "ACADEMIC_AFFAIR"]


def require_report_role(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """US8: chỉ ADMIN và ACADEMIC_AFFAIR được xem/xuất báo cáo lớp (401 nếu chưa đăng nhập)."""
    try:
        AuthService.authorize(user, REPORT_ROLES)
    except AuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return user


# ---------- US8 ----------'''


def patch_main(text: str):
    if "require_report_role" in text:
        return text, "app/main.py: đã có phân quyền báo cáo, bỏ qua"
    text = sub1_keep(
        text,
        r"(from src\.services\.auth_service import \(\n(?:    \w+,\n)*?)(    InvalidCredentialsError,\n)",
        lambda m: m.group(1) + "    AuthorizationError,\n" + m.group(2),
        "main.py: import AuthorizationError",
    )
    text = sub1(text, re.escape("# ---------- US8 ----------"), HELPER, "main.py: hàm require_report_role")
    text = sub1(
        text,
        re.escape("def class_report(class_id: str, repo: SQLiteRepository = Depends(get_repo)) -> dict:"),
        "def class_report(\n"
        "    class_id: str,\n"
        "    repo: SQLiteRepository = Depends(get_repo),\n"
        "    _user: Dict[str, Any] = Depends(require_report_role),\n"
        ") -> dict:",
        "main.py: gắn quyền cho endpoint báo cáo",
    )
    text = sub1_keep(
        text,
        r'(def class_export\(\n    class_id: str,\n    format: Literal\["csv", "xlsx"\] = Query\("csv"\),\n'
        r"    repo: SQLiteRepository = Depends\(get_repo\),\n)(\) -> Response:)",
        lambda m: m.group(1) + "    _user: Dict[str, Any] = Depends(require_report_role),\n" + m.group(2),
        "main.py: gắn quyền cho endpoint xuất file",
    )
    text = sub1_keep(
        text,
        r'("full_name": r\.full_name,\n)(\s+)("registered_at": r\.registered_at\.isoformat\(\),)',
        lambda m: m.group(1) + m.group(2) + '"email": r.email,\n' + m.group(2) + m.group(3),
        "main.py: JSON báo cáo có email",
    )
    return text, "app/main.py: gắn quyền ADMIN/ACADEMIC_AFFAIR cho báo cáo/xuất file, JSON có email"


# ------------------------------------------------------------------- tests
AUTH_HELPER_AND_CLIENT = '''def auth_headers(db_path, username="report_admin", role="ADMIN"):
    """Tạo người dùng với vai trò `role`, đăng nhập và trả về header Bearer token."""
    from src.services.auth_service import AuthService  # noqa: E402

    conn = _open_sqlite_connection(str(db_path))
    try:
        AuthService(conn).register_user(username, "Passw0rd!123", role, f"Test {role}")
    finally:
        conn.close()
    res = TestClient(app).post(
        "/api/auth/login", json={"username": username, "password": "Passw0rd!123"}
    )
    assert res.status_code == 200, res.text
    return {"Authorization": "Bearer " + res.json()["access_token"]}


@pytest.fixture
def client(db_path):
    """Client đã đăng nhập ADMIN (báo cáo/xuất danh sách lớp yêu cầu ADMIN/ACADEMIC_AFFAIR)."""
    c = TestClient(app)
    c.headers.update(auth_headers(db_path))
    yield c
'''


def patch_test_api(text: str):
    if "def auth_headers" in text:
        return text, "tests/test_api.py: đã có auth_headers, bỏ qua"
    text = sub1(
        text,
        r"@pytest\.fixture\ndef client\(db_path\):\n    yield TestClient\(app\)\n",
        AUTH_HELPER_AND_CLIENT,
        "test_api.py: fixture client đăng nhập ADMIN",
    )
    return text, "tests/test_api.py: client tự đăng nhập ADMIN"


def patch_test_reporting(text: str):
    old = 'assert rows[1][3] == "20/11/2026 09:00"'
    if old not in text:
        return text, "tests/test_reporting.py: không có dòng cần sửa (bỏ qua, chạy pytest để kiểm tra)"
    return (
        text.replace(old, 'assert rows[1][-1] == "20/11/2026 09:00"'),
        "tests/test_reporting.py: cột ngày giờ giờ là cột cuối",
    )


NEW_TEST = '''"""US8: phân quyền báo cáo/xuất danh sách lớp, cột email, và hồi quy các route US1-US8."""

import csv
import io

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from app.main import _open_sqlite_connection, app  # noqa: E402
from src.services.connection import SCHEMA_DDL  # noqa: E402
from src.services.registration_service import RegistrationService  # noqa: E402
from tests.sqlite_seed import seed_sample  # noqa: E402

REPORT = "/api/classes/INT201-01/enrollments/report"
EXPORT = "/api/classes/INT201-01/enrollments/export"
URLS = [REPORT, EXPORT + "?format=csv", EXPORT + "?format=xlsx"]
EXPECTED_HEADERS = ["STT", "Mã SV", "Họ tên", "Email", "Ngày giờ ĐK"]


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "rbac_test.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(path))
    conn = _open_sqlite_connection(str(path))
    RegistrationService(conn)
    conn.executescript(SCHEMA_DDL)
    seed_sample(conn, active_status="ENROLLED")
    conn.close()
    return path


def _login_headers(db_path, role):
    from src.services.auth_service import AuthService

    username = "user_" + role.lower()
    conn = _open_sqlite_connection(str(db_path))
    try:
        AuthService(conn).register_user(username, "Passw0rd!123", role, "Test " + role)
    finally:
        conn.close()
    res = TestClient(app).post(
        "/api/auth/login", json={"username": username, "password": "Passw0rd!123"}
    )
    assert res.status_code == 200, res.text
    return {"Authorization": "Bearer " + res.json()["access_token"]}


def _client(db_path, role=None):
    c = TestClient(app)
    if role:
        c.headers.update(_login_headers(db_path, role))
    return c


# ---------- phân quyền ----------
@pytest.mark.parametrize("url", URLS)
def test_unauthenticated_gets_401(db_path, url):
    assert _client(db_path).get(url).status_code == 401


@pytest.mark.parametrize("url", URLS)
def test_student_gets_403(db_path, url):
    assert _client(db_path, "STUDENT").get(url).status_code == 403


@pytest.mark.parametrize("url", URLS)
@pytest.mark.parametrize("role", ["ADMIN", "ACADEMIC_AFFAIR"])
def test_allowed_roles_get_200(db_path, role, url):
    assert _client(db_path, role).get(url).status_code == 200


def test_unauthorised_user_cannot_probe_unknown_class(db_path):
    res = _client(db_path, "STUDENT").get("/api/classes/NOPE/enrollments/report")
    assert res.status_code == 403


def test_garbage_token_gets_401(db_path):
    res = TestClient(app).get(REPORT, headers={"Authorization": "Bearer khong-hop-le"})
    assert res.status_code == 401


# ---------- email (AC8.1) ----------
def test_report_json_has_email_for_every_student(db_path):
    data = _client(db_path, "ADMIN").get(REPORT).json()
    assert data["students"]
    for student in data["students"]:
        assert student["email"]


def test_csv_header_and_email_column(db_path):
    res = _client(db_path, "ACADEMIC_AFFAIR").get(EXPORT + "?format=csv")
    rows = list(csv.reader(io.StringIO(res.content.decode("utf-8-sig"))))
    assert rows[0] == EXPECTED_HEADERS
    assert rows[1][3]


def test_xlsx_header_and_email_column(db_path):
    res = _client(db_path, "ADMIN").get(EXPORT + "?format=xlsx")
    ws = load_workbook(io.BytesIO(res.content)).active
    values = [[c.value for c in row] for row in ws.iter_rows()]
    header_idx = next(i for i, r in enumerate(values) if r[0] == "STT")
    assert values[header_idx][:5] == EXPECTED_HEADERS
    assert values[header_idx + 1][3]


def test_export_invalid_format_is_422_for_admin(db_path):
    assert _client(db_path, "ADMIN").get(EXPORT + "?format=pdf").status_code == 422


# ---------- hồi quy: các route của US1-US8 vẫn còn ----------
EXPECTED_ROUTES = {
    ("POST", "/api/auth/register"),  # US1
    ("POST", "/api/auth/login"),  # US1
    ("GET", "/api/auth/me"),  # US1
    ("POST", "/api/registrations"),  # US3
    ("POST", "/api/enrollments/validate"),  # US4
    ("POST", "/api/enrollments"),  # US4
    ("DELETE", "/api/enrollments/{section_id}"),  # US5
    ("GET", "/api/students/{student_id}/schedule-tuition"),  # US6
    ("GET", "/api/classes/{class_id}/enrollments/report"),  # US8
    ("GET", "/api/classes/{class_id}/enrollments/export"),  # US8
}


def test_all_user_story_routes_are_registered():
    present = {
        (method, route.path)
        for route in app.routes
        for method in getattr(route, "methods", None) or ()
    }
    missing = EXPECTED_ROUTES - present
    assert not missing, f"Mất route: {sorted(missing)}"


def test_health_endpoint_stays_public(db_path):
    assert TestClient(app).get("/health").status_code == 200
'''


def main() -> int:
    plan = [
        ("app/models.py", patch_models),
        ("app/repository.py", patch_repository),
        ("app/reporting.py", patch_reporting),
        ("app/main.py", patch_main),
        ("tests/test_api.py", patch_test_api),
        ("tests/test_reporting.py", patch_test_reporting),
    ]
    results = []
    try:
        for rel, fn in plan:
            path, text, crlf = load(rel)
            new_text, note = fn(text)
            if rel.endswith(".py"):
                compile(new_text, rel, "exec")  # bắt lỗi cú pháp trước khi ghi
            results.append((path, new_text, crlf, note, new_text != text))
        compile(NEW_TEST, "tests/test_report_rbac.py", "exec")
    except PatchError as exc:
        print(f"\nDỪNG, chưa sửa file nào. Lý do: {exc}")
        print("Bạn chụp màn hình thông báo này gửi lại để mình chỉnh script.")
        return 1
    except SyntaxError as exc:
        print(f"\nDỪNG, chưa sửa file nào. Bản vá làm sai cú pháp: {exc}")
        return 1

    for path, new_text, crlf, _note, changed in results:
        if changed:
            data = new_text.replace("\n", "\r\n") if crlf else new_text
            path.write_bytes(data.encode("utf-8"))

    test_path = ROOT / "tests" / "test_report_rbac.py"
    test_path.write_text(NEW_TEST, encoding="utf-8", newline="\n")

    print("\nĐÃ ÁP DỤNG BẢN VÁ:")
    for _path, _text, _crlf, note, _changed in results:
        print("  -", note)
    print("  - tests/test_report_rbac.py: tạo mới")
    print("\nBước tiếp theo:  pip install -r requirements.txt  &&  pytest -q")
    return 0


if __name__ == "__main__":
    sys.exit(main())