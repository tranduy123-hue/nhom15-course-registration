"""Test tích hợp US4 (validation) trên SQLite thật - DKMH-15."""

from __future__ import annotations

from datetime import datetime

import pytest

from app.models import EnrollmentStatus
from app.repository import NotFoundError, SQLiteRepository
from app.validation import (
    ALREADY_REGISTERED,
    CREDIT_LIMIT_EXCEEDED,
    MAX_CREDITS_PER_SEMESTER,
    PREREQUISITE_NOT_MET,
    SCHEDULE_CONFLICT,
    validate_enrollment,
)
from src.services.registration_service import RegistrationService
from tests.sqlite_seed import (
    add_academic_record,
    add_course,
    add_enrollment,
    add_section,
)


def _codes(result):
    return [v.code for v in result.violations]


# ---------- ánh xạ dữ liệu từ SQLite ----------
def test_student_completed_courses_come_from_academic_records(sqlite_repo):
    assert sqlite_repo.get_student("SV003").completed_courses == frozenset({"INT101", "INT201"})
    assert sqlite_repo.get_student("SV001").completed_courses == frozenset({"INT101"})
    assert sqlite_repo.get_student("SV002").completed_courses == frozenset()
    assert sqlite_repo.get_student("SV001").full_name == "Nguyễn Văn An"


def test_course_prerequisites_are_mapped_to_codes(sqlite_repo):
    course = sqlite_repo.get_course("INT301")
    assert course.prerequisites == ("INT201",)
    assert course.credits == 3
    assert sqlite_repo.get_course("INT101").prerequisites == ()


def test_class_section_mapping(sqlite_repo):
    section = sqlite_repo.get_class("INT201-01")
    assert (section.id, section.course_code, section.weekday) == ("INT201-01", "INT201", 2)
    assert (section.start_period, section.end_period) == (1, 3)
    assert (section.capacity, section.semester, section.lecturer) == (40, "2026-1", "TS. Phạm Văn D")


def test_registered_classes_and_enrollments(sqlite_repo, sqlite_conn):
    add_enrollment(sqlite_conn, "SV002", "INT201-01", status="CANCELLED")
    assert [c.id for c in sqlite_repo.registered_classes_of("SV001")] == ["INT201-01"]
    assert sqlite_repo.registered_classes_of("SV002") == []  # đã hủy thì không tính

    enrollments = sqlite_repo.registered_enrollments_of_class("INT201-01")
    assert [e.student_id for e in enrollments] == ["SV001", "SV003"]
    assert enrollments[0].registered_at == datetime(2026, 11, 20, 16, 0)  # 09:00 UTC = 16:00 giờ Việt Nam
    assert all(e.status is EnrollmentStatus.REGISTERED for e in enrollments)


@pytest.mark.parametrize(
    "call, arg",
    [
        ("get_student", "KHONG_CO"),
        ("get_course", "KHONG_CO"),
        ("get_class", "KHONG_CO"),
        ("registered_enrollments_of_class", "KHONG_CO"),
    ],
)
def test_unknown_entities_raise_not_found(sqlite_repo, call, arg):
    with pytest.raises(NotFoundError):
        getattr(sqlite_repo, call)(arg)


# ---------- luật 1: môn tiên quyết ----------
def test_ok_when_prerequisite_done_and_no_conflict(sqlite_repo):
    result = validate_enrollment(sqlite_repo, "SV003", "INT301-01")
    assert result.ok and result.violations == ()


def test_reject_missing_prerequisite(sqlite_repo):
    result = validate_enrollment(sqlite_repo, "SV002", "INT201-01")
    assert _codes(result) == [PREREQUISITE_NOT_MET]
    assert result.violations[0].related == ("INT101",)


def test_prerequisite_with_grade_below_5_is_not_met(sqlite_repo, sqlite_conn):
    add_academic_record(sqlite_conn, "SV002", "INT101", grade=4.5, is_passed=1)
    assert _codes(validate_enrollment(sqlite_repo, "SV002", "INT201-01")) == [PREREQUISITE_NOT_MET]


def test_prerequisite_not_passed_is_not_met_even_with_high_grade(sqlite_repo, sqlite_conn):
    add_academic_record(sqlite_conn, "SV002", "INT101", grade=9.0, is_passed=0)
    assert _codes(validate_enrollment(sqlite_repo, "SV002", "INT201-01")) == [PREREQUISITE_NOT_MET]


def test_prerequisite_with_grade_exactly_5_is_met(sqlite_repo, sqlite_conn):
    add_academic_record(sqlite_conn, "SV002", "INT101", grade=5.0, is_passed=1)
    assert validate_enrollment(sqlite_repo, "SV002", "INT201-01").ok


# ---------- luật 2: trùng tiết ----------
def test_reject_schedule_conflict(sqlite_repo):
    # SV001 đang học INT201-01 (Thứ 2, tiết 1-3); MAT101-01 (Thứ 2, tiết 2-4) trùng
    result = validate_enrollment(sqlite_repo, "SV001", "MAT101-01")
    assert _codes(result) == [SCHEDULE_CONFLICT]
    assert result.violations[0].related == ("INT201-01",)
    assert "tiết 1-3" in result.violations[0].message


def test_periods_sharing_one_period_conflict(sqlite_repo, sqlite_conn):
    add_course(sqlite_conn, "PHY101")
    add_section(sqlite_conn, "PHY101-01", "PHY101", day=2, start_period=3, end_period=5)
    assert _codes(validate_enrollment(sqlite_repo, "SV001", "PHY101-01")) == [SCHEDULE_CONFLICT]


def test_adjacent_periods_do_not_conflict(sqlite_repo, sqlite_conn):
    add_course(sqlite_conn, "PHY101")
    add_section(sqlite_conn, "PHY101-01", "PHY101", day=2, start_period=4, end_period=6)
    assert validate_enrollment(sqlite_repo, "SV001", "PHY101-01").ok


def test_same_periods_on_different_day_do_not_conflict(sqlite_repo, sqlite_conn):
    add_course(sqlite_conn, "PHY101")
    add_section(sqlite_conn, "PHY101-01", "PHY101", day=3, start_period=1, end_period=3)
    assert validate_enrollment(sqlite_repo, "SV001", "PHY101-01").ok


def test_same_slot_in_another_semester_does_not_conflict(sqlite_repo, sqlite_conn):
    add_course(sqlite_conn, "PHY101")
    add_section(sqlite_conn, "PHY101-01", "PHY101", 2, 1, 3, semester="2026-2")
    assert validate_enrollment(sqlite_repo, "SV001", "PHY101-01").ok


# ---------- luật 3: giới hạn 24 tín chỉ ----------
def _register_credits(conn, student, credits, semester="2026-1"):
    """Cho ``student`` đăng ký một lớp thêm ``credits`` tín chỉ vào Thứ 6 (không trùng lịch)."""
    add_course(conn, "BIG", credits)
    add_section(conn, "BIG-01", "BIG", day=6, start_period=1, end_period=3, semester=semester)
    add_enrollment(conn, student, "BIG-01")


def test_credit_limit_exceeded(sqlite_repo, sqlite_conn):
    # SV003 đang có INT201 (3 TC) + 21 TC = 24 TC; thêm INT301 (3 TC) -> 27 TC
    _register_credits(sqlite_conn, "SV003", 21)
    result = validate_enrollment(sqlite_repo, "SV003", "INT301-01")
    assert _codes(result) == [CREDIT_LIMIT_EXCEEDED]
    assert str(MAX_CREDITS_PER_SEMESTER) in result.violations[0].message


def test_credit_total_exactly_24_is_allowed(sqlite_repo, sqlite_conn):
    # 3 (INT201) + 18 = 21 TC; thêm INT301 (3 TC) -> đúng 24 TC
    _register_credits(sqlite_conn, "SV003", 18)
    assert validate_enrollment(sqlite_repo, "SV003", "INT301-01").ok


def test_credits_of_other_semesters_are_not_counted(sqlite_repo, sqlite_conn):
    _register_credits(sqlite_conn, "SV003", 21, semester="2025-2")
    assert validate_enrollment(sqlite_repo, "SV003", "INT301-01").ok


def test_cancelled_enrollment_does_not_count_for_credits(sqlite_repo, sqlite_conn):
    add_course(sqlite_conn, "BIG", 21)
    add_section(sqlite_conn, "BIG-01", "BIG", day=6, start_period=1, end_period=3)
    add_enrollment(sqlite_conn, "SV003", "BIG-01", status="CANCELLED")
    assert validate_enrollment(sqlite_repo, "SV003", "INT301-01").ok


# ---------- trạng thái đăng ký ----------
def test_reject_duplicate_enrollment(sqlite_repo):
    assert _codes(validate_enrollment(sqlite_repo, "SV001", "INT201-01")) == [ALREADY_REGISTERED]


def test_cancelled_enrollment_does_not_cause_conflict_or_duplicate(sqlite_repo, sqlite_conn):
    add_enrollment(sqlite_conn, "SV002", "MAT101-01", status="CANCELLED")
    assert validate_enrollment(sqlite_repo, "SV002", "MAT101-01").ok


def test_report_all_violations_at_once(sqlite_repo, sqlite_conn):
    # SV002: thiếu INT101, đang học MAT101-01 (trùng INT201-01), và đã đủ 24 TC
    add_enrollment(sqlite_conn, "SV002", "MAT101-01")
    _register_credits(sqlite_conn, "SV002", 21)
    result = validate_enrollment(sqlite_repo, "SV002", "INT201-01")
    assert set(_codes(result)) == {PREREQUISITE_NOT_MET, SCHEDULE_CONFLICT, CREDIT_LIMIT_EXCEEDED}


def test_unknown_student_or_class(sqlite_repo):
    with pytest.raises(NotFoundError):
        validate_enrollment(sqlite_repo, "KHONG_CO", "INT201-01")
    with pytest.raises(NotFoundError):
        validate_enrollment(sqlite_repo, "SV001", "KHONG_CO")


def test_validation_is_read_only(sqlite_repo, sqlite_conn):
    before = sqlite_conn.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0]
    validate_enrollment(sqlite_repo, "SV003", "INT301-01")
    validate_enrollment(sqlite_repo, "SV002", "INT201-01")
    assert sqlite_conn.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0] == before


# ---------- đồng bộ với RegistrationService (bảng do service tự tạo, status ENROLLED) ----------
def test_enrolled_status_written_by_registration_service_is_active(legacy_conn):
    repo = SQLiteRepository(legacy_conn)
    assert [c.id for c in repo.registered_classes_of("SV001")] == ["INT201-01"]
    assert [e.student_id for e in repo.registered_enrollments_of_class("INT201-01")] == [
        "SV001",
        "SV003",
    ]
    assert _codes(validate_enrollment(repo, "SV001", "INT201-01")) == [ALREADY_REGISTERED]


def test_validation_stays_in_sync_with_registration_service(legacy_conn):
    repo = SQLiteRepository(legacy_conn)
    assert validate_enrollment(repo, "SV003", "INT301-01").ok

    student_pk, section_pk = repo.internal_ids("SV003", "INT301-01")
    RegistrationService(legacy_conn).register_course(student_pk, section_pk)

    # Đăng ký xong qua RegistrationService thì US4 nhìn thấy ngay trên cùng DB
    assert _codes(validate_enrollment(repo, "SV003", "INT301-01")) == [ALREADY_REGISTERED]
    assert [e.student_id for e in repo.registered_enrollments_of_class("INT301-01")] == ["SV003"]


def test_internal_ids_unknown(legacy_conn):
    repo = SQLiteRepository(legacy_conn)
    with pytest.raises(NotFoundError):
        repo.internal_ids("KHONG_CO", "INT201-01")
    with pytest.raises(NotFoundError):
        repo.internal_ids("SV001", "KHONG_CO")
