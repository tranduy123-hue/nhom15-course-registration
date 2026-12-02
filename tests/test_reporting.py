import csv
import io
import pytest
from openpyxl import load_workbook

from app.repository import NotFoundError
from app.reporting import HEADERS, build_report, export_csv, export_xlsx
from tests.sqlite_seed import add_enrollment, add_student

# Các test dưới đây chạy trên SQLite thật (fixture ``sqlite_repo`` / ``sqlite_conn`` trong conftest).


def test_build_report_counts_only_registered(sqlite_repo, sqlite_conn):
    add_enrollment(sqlite_conn, "SV002", "INT201-01", status="CANCELLED")
    report = build_report(sqlite_repo, "INT201-01")
    assert report.total == 2
    assert [r.student_id for r in report.rows] == ["SV001", "SV003"]
    assert [r.index for r in report.rows] == [1, 2]
    assert report.capacity == 40
    assert report.fill_rate == pytest.approx(2 / 40)


def test_empty_class_report(sqlite_repo):
    report = build_report(sqlite_repo, "INT301-01")
    assert report.total == 0
    assert report.rows == ()


def test_unknown_class(sqlite_repo):
    with pytest.raises(NotFoundError):
        build_report(sqlite_repo, "KHONG_CO")


def test_fill_rate_zero_when_no_capacity(sqlite_repo):
    from dataclasses import replace

    report = build_report(sqlite_repo, "INT201-01")
    assert replace(report, capacity=0).fill_rate == 0.0


def test_csv_export_utf8_bom_and_content(sqlite_repo):
    data = export_csv(build_report(sqlite_repo, "INT201-01"))
    assert data.startswith(b"\xef\xbb\xbf")  # BOM cho Excel
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    assert tuple(rows[0]) == HEADERS
    assert rows[1][:3] == ["1", "SV001", "Nguyễn Văn An"]
    assert rows[1][3] == "20/11/2026 09:00"
    assert len(rows) == 3


def test_xlsx_export_content(sqlite_repo):
    data = export_xlsx(build_report(sqlite_repo, "INT201-01"))
    ws = load_workbook(io.BytesIO(data)).active
    values = [[c.value for c in row] for row in ws.iter_rows()]
    header_idx = next(i for i, r in enumerate(values) if r[0] == "STT")
    assert tuple(values[header_idx]) == HEADERS
    assert values[header_idx + 1][1:3] == ["SV001", "Nguyễn Văn An"]
    assert "Sĩ số: 2/40" in [r[0] for r in values]


@pytest.mark.parametrize("evil", ["=HYPERLINK(\"http://x\")", "+1+1", "-2+3", "@SUM(A1)"])
def test_formula_injection_is_neutralised(sqlite_repo, sqlite_conn, evil):
    add_student(sqlite_conn, "SV999", evil)
    add_enrollment(sqlite_conn, "SV999", "INT201-01", registered_at="2026-11-22 00:00:00")
    report = build_report(sqlite_repo, "INT201-01")

    csv_rows = list(csv.reader(io.StringIO(export_csv(report).decode("utf-8-sig"))))
    assert csv_rows[-1][2] == "'" + evil

    ws = load_workbook(io.BytesIO(export_xlsx(report))).active
    cell = [c for row in ws.iter_rows() for c in row if c.value == "'" + evil]
    assert cell and cell[0].data_type == "s"  # chuỗi, không phải công thức


def test_report_class_info_comes_from_sqlite(sqlite_repo):
    report = build_report(sqlite_repo, "INT201-01")
    assert (report.course_code, report.course_name) == ("INT201", "Cấu trúc dữ liệu")
    assert report.lecturer == "TS. Phạm Văn D"
    assert [r.full_name for r in report.rows] == ["Nguyễn Văn An", "Lê Minh Châu"]


def test_report_sees_enrollment_made_by_registration_service(legacy_conn):
    from app.repository import SQLiteRepository
    from src.services.registration_service import RegistrationService

    repo = SQLiteRepository(legacy_conn)
    student_pk, section_pk = repo.internal_ids("SV002", "MAT101-01")
    RegistrationService(legacy_conn).register_course(student_pk, section_pk)

    report = build_report(repo, "MAT101-01")
    assert [r.student_id for r in report.rows] == ["SV002"]
    assert report.fill_rate == pytest.approx(1 / 60)


def test_report_also_works_with_in_memory_repository(repo):
    """InMemoryRepository vẫn thỏa giao diện Repository (dùng cho unit test nhanh)."""
    assert build_report(repo, "INT201-01").total == 2
