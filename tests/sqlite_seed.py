"""Dữ liệu mẫu SQLite dùng chung cho test US4/US8.

Tương đương ``app.repository.seed_repository`` nhưng nằm trong SQLite thật:

- Môn: INT101, INT201 (tiên quyết INT101), INT301 (tiên quyết INT201), MAT101 - đều 3 tín chỉ.
- Sinh viên: SV001 (đã qua INT101), SV002 (chưa qua môn nào), SV003 (đã qua INT101, INT201).
- Lớp (học kỳ 2026-1): INT201-01 (Thứ 2, tiết 1-3), MAT101-01 (Thứ 2, tiết 2-4, trùng INT201-01),
  INT301-01 (Thứ 4, tiết 6-8).
- Đăng ký: SV001 và SV003 đang học INT201-01.

``active_status`` là giá trị cột ``enrollments.status`` cho đăng ký đang hiệu lực:
``REGISTERED`` với ``SCHEMA_DDL`` chuẩn, ``ENROLLED`` với bảng do ``RegistrationService`` tự tạo.
"""

from __future__ import annotations

import sqlite3

SEMESTER = "2026-1"


def seed_sample(conn: sqlite3.Connection, active_status: str = "REGISTERED") -> None:
    conn.executescript(
        """
        INSERT INTO students (id, student_code, full_name, email, major, academic_year, class_group) VALUES
            (1, 'SV001', 'Nguyễn Văn An', 'sv001@example.com', 'CNTT', 2024, 'CNTT-K24A'),
            (2, 'SV002', 'Trần Thị Bình', 'sv002@example.com', 'CNTT', 2024, 'CNTT-K24A'),
            (3, 'SV003', 'Lê Minh Châu', 'sv003@example.com', 'CNTT', 2024, 'CNTT-K24B');

        INSERT INTO courses (id, course_code, course_name, credits, department) VALUES
            (1, 'INT101', 'Nhập môn lập trình', 3, 'CNTT'),
            (2, 'INT201', 'Cấu trúc dữ liệu', 3, 'CNTT'),
            (3, 'INT301', 'Cơ sở dữ liệu', 3, 'CNTT'),
            (4, 'MAT101', 'Giải tích 1', 3, 'Toán');

        INSERT INTO prerequisites (course_id, prerequisite_course_id) VALUES (2, 1), (3, 2);

        INSERT INTO academic_records (student_id, course_id, grade, is_passed) VALUES
            (1, 1, 8.0, 1),
            (3, 1, 7.5, 1),
            (3, 2, 6.0, 1);
        """
    )
    conn.executemany(
        """
        INSERT INTO class_sections
            (id, section_code, course_id, semester, max_capacity, enrolled_count,
             day_of_week, start_period, end_period, room, lecturer)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (1, "INT201-01", 2, SEMESTER, 40, 2, 2, 1, 3, "A101", "TS. Phạm Văn D"),
            (2, "MAT101-01", 4, SEMESTER, 60, 0, 2, 2, 4, "B202", "ThS. Hoàng Thị E"),
            (3, "INT301-01", 3, SEMESTER, 40, 0, 4, 6, 8, "A102", "TS. Vũ Văn G"),
        ],
    )
    conn.executemany(
        "INSERT INTO enrollments (student_id, section_id, registered_at, status) VALUES (?, ?, ?, ?)",
        [
            (1, 1, "2026-11-20 09:00:00", active_status),
            (3, 1, "2026-11-20 09:05:00", active_status),
        ],
    )
    conn.commit()


# --- helper thêm dữ liệu cho từng test ---
def add_student(
    conn: sqlite3.Connection, code: str, full_name: str, class_group: str = "CNTT-K24A"
) -> int:
    cur = conn.execute(
        "INSERT INTO students (student_code, full_name, email, major, academic_year, class_group) "
        "VALUES (?, ?, ?, 'CNTT', 2024, ?)",
        (code, full_name, f"{code.lower()}@example.com", class_group),
    )
    conn.commit()
    return cur.lastrowid


def add_course(conn: sqlite3.Connection, code: str, credits: int = 3) -> int:
    cur = conn.execute(
        "INSERT INTO courses (course_code, course_name, credits, department) VALUES (?, ?, ?, 'CNTT')",
        (code, f"Môn {code}", credits),
    )
    conn.commit()
    return cur.lastrowid


def add_section(
    conn: sqlite3.Connection,
    code: str,
    course_code: str,
    day: int,
    start_period: int,
    end_period: int,
    semester: str = SEMESTER,
    capacity: int = 40,
) -> int:
    course_id = conn.execute(
        "SELECT id FROM courses WHERE course_code = ?", (course_code,)
    ).fetchone()[0]
    cur = conn.execute(
        """
        INSERT INTO class_sections
            (section_code, course_id, semester, max_capacity, day_of_week,
             start_period, end_period, room, lecturer)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'P1', 'GV')
        """,
        (code, course_id, semester, capacity, day, start_period, end_period),
    )
    conn.commit()
    return cur.lastrowid


def add_enrollment(
    conn: sqlite3.Connection,
    student_code: str,
    section_code: str,
    status: str = "REGISTERED",
    registered_at: str = "2026-11-21 08:00:00",
) -> None:
    conn.execute(
        """
        INSERT INTO enrollments (student_id, section_id, registered_at, status)
        SELECT s.id, cs.id, ?, ?
        FROM students s, class_sections cs
        WHERE s.student_code = ? AND cs.section_code = ?
        """,
        (registered_at, status, student_code, section_code),
    )
    conn.commit()


def add_academic_record(
    conn: sqlite3.Connection, student_code: str, course_code: str, grade: float, is_passed: int
) -> None:
    conn.execute(
        """
        INSERT INTO academic_records (student_id, course_id, grade, is_passed)
        SELECT s.id, c.id, ?, ?
        FROM students s, courses c
        WHERE s.student_code = ? AND c.course_code = ?
        """,
        (grade, is_passed, student_code, course_code),
    )
    conn.commit()
