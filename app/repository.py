"""Kho dữ liệu cho validation (US4) và reporting (US8).

- ``SQLiteRepository``: adapter đọc trực tiếp CSDL SQLite dùng chung với
  ``RegistrationService`` (dùng khi chạy API thật).
- ``InMemoryRepository``: bản trong bộ nhớ, chỉ dùng cho unit test / demo nhanh.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, time, timedelta
from typing import Protocol

from .models import (
    ClassRoster,
    ClassSection,
    Course,
    Enrollment,
    EnrollmentStatus,
    RosterEntry,
    Student,
)

# Trạng thái đăng ký "đang hiệu lực". ``ENROLLED`` là giá trị RegistrationService
# (DKMH-7) ghi khi tự tạo bảng; ``REGISTERED`` là giá trị trong SCHEMA_DDL chuẩn.
ACTIVE_ENROLLMENT_STATUSES = ("REGISTERED", "ENROLLED")
PASSING_GRADE = 5.0  # điểm tối thiểu để tính là đã qua môn
PERIOD_MINUTES = 50  # mỗi tiết 50 phút, tiết 1 bắt đầu lúc 07:00 (chỉ dùng để hiển thị)


class NotFoundError(LookupError):
    """Không tìm thấy sinh viên / môn học / lớp học phần."""


class Repository(Protocol):
    """Giao diện tối thiểu mà validation và reporting cần."""

    def get_student(self, student_id: str) -> Student: ...

    def get_course(self, code: str) -> Course: ...

    def get_class(self, class_id: str) -> ClassSection: ...

    def registered_classes_of(self, student_id: str) -> list[ClassSection]: ...

    def registered_enrollments_of_class(self, class_id: str) -> list[Enrollment]: ...

    def class_roster(self, class_id: str) -> ClassRoster: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self._students: dict[str, Student] = {}
        self._courses: dict[str, Course] = {}
        self._classes: dict[str, ClassSection] = {}
        self._enrollments: list[Enrollment] = []

    # --- thêm dữ liệu ---
    def add_student(self, student: Student) -> None:
        self._students[student.id] = student

    def add_course(self, course: Course) -> None:
        self._courses[course.code] = course

    def add_class(self, section: ClassSection) -> None:
        self._classes[section.id] = section

    def add_enrollment(self, enrollment: Enrollment) -> None:
        self._enrollments.append(enrollment)

    # --- truy vấn ---
    def get_student(self, student_id: str) -> Student:
        try:
            return self._students[student_id]
        except KeyError:
            raise NotFoundError(f"Không tìm thấy sinh viên '{student_id}'") from None

    def get_course(self, code: str) -> Course:
        try:
            return self._courses[code]
        except KeyError:
            raise NotFoundError(f"Không tìm thấy môn học '{code}'") from None

    def get_class(self, class_id: str) -> ClassSection:
        try:
            return self._classes[class_id]
        except KeyError:
            raise NotFoundError(f"Không tìm thấy lớp học phần '{class_id}'") from None

    def registered_classes_of(self, student_id: str) -> list[ClassSection]:
        return [
            self._classes[e.class_id]
            for e in self._enrollments
            if e.student_id == student_id and e.status is EnrollmentStatus.REGISTERED
        ]

    def registered_enrollments_of_class(self, class_id: str) -> list[Enrollment]:
        return [
            e
            for e in self._enrollments
            if e.class_id == class_id and e.status is EnrollmentStatus.REGISTERED
        ]

    def class_roster(self, class_id: str) -> ClassRoster:
        section = self.get_class(class_id)
        course = self.get_course(section.course_code)
        entries: dict[str, RosterEntry] = {}
        for e in self.registered_enrollments_of_class(class_id):
            student = self.get_student(e.student_id)
            entries[student.id] = RosterEntry(
                student.id, student.full_name, student.class_group, student.email, e.registered_at
            )
        return ClassRoster(
            class_id=section.id,
            course_code=course.code,
            course_name=course.name,
            lecturer=section.lecturer,
            capacity=section.capacity,
            semester=section.semester,
            entries=tuple(sorted(entries.values(), key=lambda r: r.student_id)),
        )


VIETNAM_UTC_OFFSET = timedelta(hours=7)


def _utc_to_vietnam(value: str) -> datetime:
    """SQLite lưu ``registered_at`` bằng ``datetime('now')`` (UTC); báo cáo hiển thị giờ Việt Nam (UTC+7)."""
    return datetime.fromisoformat(value) + VIETNAM_UTC_OFFSET


def _period_time(period: int, *, end: bool = False) -> time:
    minutes = 7 * 60 + (period - 1) * PERIOD_MINUTES + (PERIOD_MINUTES if end else 0)
    return time(minutes // 60, minutes % 60)


class SQLiteRepository:
    """Đọc dữ liệu từ SQLite (6 bảng trong ``SCHEMA_DDL``) theo giao diện ``Repository``.

    - Sinh viên được định danh bằng ``students.student_code`` (MSSV).
    - Lớp học phần được định danh bằng ``class_sections.section_code``; nếu cùng mã
      xuất hiện ở nhiều học kỳ thì lấy lớp được tạo gần nhất.
    - Môn đã hoàn thành = ``academic_records`` có ``is_passed = 1`` và ``grade >= 5.0``.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    # --- tiện ích truy vấn ---
    def _all(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        cur = self._conn.cursor()
        cur.row_factory = sqlite3.Row
        return cur.execute(sql, params).fetchall()

    def _one(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        rows = self._all(sql, params)
        return rows[0] if rows else None

    @staticmethod
    def _status_filter(column: str = "e.status") -> str:
        return f"{column} IN ({', '.join('?' for _ in ACTIVE_ENROLLMENT_STATUSES)})"

    _SECTION_SELECT = """
        SELECT cs.id, cs.section_code, c.course_code, cs.semester, cs.max_capacity,
               cs.day_of_week, cs.start_period, cs.end_period, cs.room, cs.lecturer
        FROM class_sections cs
        JOIN courses c ON c.id = cs.course_id
    """

    @staticmethod
    def _to_section(row: sqlite3.Row) -> ClassSection:
        return ClassSection(
            id=row["section_code"],
            course_code=row["course_code"],
            weekday=row["day_of_week"],
            start=_period_time(row["start_period"]),
            end=_period_time(row["end_period"], end=True),
            room=row["room"] or "",
            capacity=row["max_capacity"],
            lecturer=row["lecturer"] or "",
            semester=row["semester"],
            start_period=row["start_period"],
            end_period=row["end_period"],
        )

    def _class_row(self, class_id: str) -> sqlite3.Row:
        row = self._one(
            self._SECTION_SELECT + " WHERE cs.section_code = ? ORDER BY cs.id DESC LIMIT 1",
            (class_id,),
        )
        if row is None:
            raise NotFoundError(f"Không tìm thấy lớp học phần '{class_id}'")
        return row

    # --- truy vấn (cùng giao diện InMemoryRepository) ---
    def get_student(self, student_id: str) -> Student:
        row = self._one(
            "SELECT id, student_code, full_name, email, class_group FROM students "
            "WHERE student_code = ?",
            (student_id,),
        )
        if row is None:
            raise NotFoundError(f"Không tìm thấy sinh viên '{student_id}'")
        passed = self._all(
            """
            SELECT c.course_code
            FROM academic_records ar
            JOIN courses c ON c.id = ar.course_id
            WHERE ar.student_id = ? AND ar.is_passed = 1 AND ar.grade >= ?
            """,
            (row["id"], PASSING_GRADE),
        )
        return Student(
            row["student_code"],
            row["full_name"],
            frozenset(r["course_code"] for r in passed),
            row["email"] or "",
            row["class_group"] or "",
        )

    def get_course(self, code: str) -> Course:
        row = self._one(
            "SELECT id, course_code, course_name, credits FROM courses WHERE course_code = ?",
            (code,),
        )
        if row is None:
            raise NotFoundError(f"Không tìm thấy môn học '{code}'")
        prereqs = self._all(
            """
            SELECT pc.course_code
            FROM prerequisites p
            JOIN courses pc ON pc.id = p.prerequisite_course_id
            WHERE p.course_id = ?
            ORDER BY pc.course_code
            """,
            (row["id"],),
        )
        return Course(
            row["course_code"],
            row["course_name"],
            row["credits"],
            tuple(r["course_code"] for r in prereqs),
        )

    def get_class(self, class_id: str) -> ClassSection:
        return self._to_section(self._class_row(class_id))

    def registered_classes_of(self, student_id: str) -> list[ClassSection]:
        rows = self._all(
            self._SECTION_SELECT
            + """
            JOIN enrollments e ON e.section_id = cs.id
            JOIN students s ON s.id = e.student_id
            WHERE s.student_code = ? AND """
            + self._status_filter()
            + " ORDER BY cs.id",
            (student_id, *ACTIVE_ENROLLMENT_STATUSES),
        )
        return [self._to_section(r) for r in rows]

    def registered_enrollments_of_class(self, class_id: str) -> list[Enrollment]:
        section_id = self._class_row(class_id)["id"]
        rows = self._all(
            """
            SELECT s.student_code, e.registered_at
            FROM enrollments e
            JOIN students s ON s.id = e.student_id
            WHERE e.section_id = ? AND """
            + self._status_filter()
            + " ORDER BY s.student_code",
            (section_id, *ACTIVE_ENROLLMENT_STATUSES),
        )
        return [
            Enrollment(
                r["student_code"],
                class_id,
                EnrollmentStatus.REGISTERED,
                _utc_to_vietnam(r["registered_at"]),
            )
            for r in rows
        ]

    def class_roster(self, class_id: str) -> ClassRoster:
        """Thông tin lớp + sức chứa + danh sách đăng ký còn hiệu lực, đọc bằng MỘT câu lệnh.

        Một câu ``SELECT`` duy nhất là một lần đọc nguyên tử trong SQLite, nên danh sách, tổng
        số và sức chứa luôn thuộc cùng một thời điểm, không bị lệch khi đăng ký/hủy đồng thời.
        Đăng ký đã hủy bị loại; mỗi sinh viên chỉ xuất hiện một lần.
        """
        rows = self._all(
            """
            SELECT cs.section_code, c.course_code, c.course_name, cs.lecturer,
                   cs.max_capacity, cs.semester,
                   s.student_code, s.full_name, s.class_group, s.email, e.registered_at
            FROM class_sections cs
            JOIN courses c ON c.id = cs.course_id
            LEFT JOIN enrollments e ON e.section_id = cs.id AND """
            + self._status_filter("e.status")
            + """
            LEFT JOIN students s ON s.id = e.student_id
            WHERE cs.section_code = ?
            ORDER BY s.student_code
            """,
            (*ACTIVE_ENROLLMENT_STATUSES, class_id),
        )
        if not rows:
            raise NotFoundError(f"Không tìm thấy lớp học phần '{class_id}'")
        head = rows[0]
        entries: dict[str, RosterEntry] = {}
        for r in rows:
            if r["student_code"] is None or r["student_code"] in entries:
                continue
            entries[r["student_code"]] = RosterEntry(
                r["student_code"],
                r["full_name"],
                r["class_group"] or "",
                r["email"] or "",
                _utc_to_vietnam(r["registered_at"]),
            )
        return ClassRoster(
            class_id=head["section_code"],
            course_code=head["course_code"],
            course_name=head["course_name"],
            lecturer=head["lecturer"] or "",
            capacity=head["max_capacity"],
            semester=head["semester"],
            entries=tuple(entries.values()),
        )

    def internal_ids(self, student_id: str, class_id: str) -> tuple[int, int]:
        """Đổi (MSSV, mã lớp) sang khóa chính ``(students.id, class_sections.id)``
        để gọi ``RegistrationService``."""
        student = self._one("SELECT id FROM students WHERE student_code = ?", (student_id,))
        if student is None:
            raise NotFoundError(f"Không tìm thấy sinh viên '{student_id}'")
        return student["id"], self._class_row(class_id)["id"]


def seed_repository() -> InMemoryRepository:
    """Dữ liệu mẫu để chạy thử và demo."""
    repo = InMemoryRepository()

    repo.add_course(Course("INT101", "Nhập môn lập trình", 3))
    repo.add_course(Course("INT201", "Cấu trúc dữ liệu", 3, ("INT101",)))
    repo.add_course(Course("INT301", "Cơ sở dữ liệu", 3, ("INT201",)))
    repo.add_course(Course("MAT101", "Giải tích 1", 3))

    repo.add_student(
        Student("SV001", "Nguyễn Văn An", frozenset({"INT101"}), "sv001@example.com", "CNTT-K24A")
    )
    repo.add_student(
        Student("SV002", "Trần Thị Bình", frozenset(), "sv002@example.com", "CNTT-K24A")
    )
    repo.add_student(
        Student(
            "SV003", "Lê Minh Châu", frozenset({"INT101", "INT201"}), "sv003@example.com", "CNTT-K24B"
        )
    )

    repo.add_class(
        ClassSection("INT201-01", "INT201", 2, time(7, 0), time(9, 30), "A101", 40, "TS. Phạm Văn D")
    )
    repo.add_class(
        ClassSection("MAT101-01", "MAT101", 2, time(8, 0), time(10, 0), "B202", 60, "ThS. Hoàng Thị E")
    )
    repo.add_class(
        ClassSection("INT301-01", "INT301", 4, time(13, 0), time(15, 30), "A102", 40, "TS. Vũ Văn G")
    )

    repo.add_enrollment(
        Enrollment("SV001", "INT201-01", registered_at=datetime(2026, 11, 20, 9, 0))
    )
    repo.add_enrollment(
        Enrollment("SV003", "INT201-01", registered_at=datetime(2026, 11, 20, 9, 5))
    )
    return repo
