import sqlite3
from typing import Any, Dict, List, Optional, Union
from src.services.connection import DatabaseManager


def _resolve_connection(
    db: Union[sqlite3.Connection, DatabaseManager]
) -> tuple[sqlite3.Connection, bool]:
    if isinstance(db, DatabaseManager):
        return db.get_connection(), True
    return db, False


def _normalize_day(day: Union[int, str]) -> tuple[Optional[int], str]:
    if isinstance(day, int):
        if not (2 <= day <= 8):
            raise ValueError("Thứ trong tuần (day) phải nằm trong khoảng từ 2 đến 8.")
        day_label = "Chủ nhật" if day == 8 else f"Thứ {day}"
        return day, day_label

    day_str = str(day).strip()
    if not day_str:
        raise ValueError("Thứ trong tuần (day) không được để trống.")

    lowered = day_str.casefold()
    if lowered in ("cn", "chủ nhật", "chu nhat", "8"):
        return 8, "Chủ nhật"

    digits = "".join(ch for ch in day_str if ch.isdigit())
    if digits:
        day_num = int(digits)
        if not (2 <= day_num <= 8):
            raise ValueError("Thứ trong tuần (day) phải nằm trong khoảng từ 2 đến 8.")
        label = day_str if day_str.lower().startswith("thứ") else f"Thứ {day_num}"
        return day_num, label

    return None, day_str


def _format_section_row(row: sqlite3.Row) -> Dict[str, Any]:
    max_capacity = int(row["max_capacity"])
    enrolled_count = int(row["enrolled_count"])
    remaining_slots = max(0, max_capacity - enrolled_count)
    schedule_text = (
        row["schedule"]
        if row["schedule"]
        else f"Thứ {row['day_of_week']} (Tiết {row['start_period']}-{row['end_period']})"
    )

    return {
        "id": row["id"],
        "section_id": row["id"],
        "section_code": row["section_code"],
        "course_id": row["course_id"],
        "course_code": row["course_code"],
        "course_name": row["course_name"],
        "credits": row["credits"],
        "department": row["department"],
        "semester": row["semester"],
        "max_capacity": max_capacity,
        "enrolled_count": enrolled_count,
        "remaining_slots": remaining_slots,
        "is_full": remaining_slots == 0,
        "day_of_week": row["day_of_week"],
        "start_period": row["start_period"],
        "end_period": row["end_period"],
        "schedule": schedule_text,
        "room": row["room"],
        "lecturer": row["lecturer"],
        "status": row["status"],
    }


def search_courses(
    db: Union[sqlite3.Connection, DatabaseManager],
    keyword: str = "",
) -> List[Dict[str, Any]]:
    conn, should_close = _resolve_connection(db)
    try:
        rows = conn.execute(
            """
            SELECT id, course_code, course_name, credits, department
            FROM courses
            ORDER BY course_code ASC
            """
        ).fetchall()

        clean_kw = keyword.strip().casefold()
        results: List[Dict[str, Any]] = []

        for row in rows:
            if (
                not clean_kw
                or clean_kw in row["course_code"].casefold()
                or clean_kw in row["course_name"].casefold()
            ):
                results.append(
                    {
                        "id": row["id"],
                        "course_code": row["course_code"],
                        "course_name": row["course_name"],
                        "credits": row["credits"],
                        "department": row["department"],
                    }
                )
        return results
    finally:
        if should_close:
            conn.close()


def get_open_sections(
    db: Union[sqlite3.Connection, DatabaseManager],
    semester: str,
    department: Optional[str] = None,
    course_code: Optional[str] = None,
) -> List[Dict[str, Any]]:
    conn, should_close = _resolve_connection(db)
    try:
        query = """
            SELECT
                cs.id, cs.section_code, cs.course_id,
                c.course_code, c.course_name, c.credits, c.department,
                cs.semester, cs.max_capacity, cs.enrolled_count,
                cs.day_of_week, cs.start_period, cs.end_period,
                cs.schedule, cs.room, cs.lecturer, cs.status
            FROM class_sections cs
            JOIN courses c ON cs.course_id = c.id
            WHERE cs.semester = ? AND cs.status IN ('OPEN', 'FULL')
        """
        params: List[Any] = [semester]

        if department and department.strip():
            query += " AND LOWER(c.department) = LOWER(?)"
            params.append(department.strip())

        if course_code and course_code.strip():
            query += " AND LOWER(c.course_code) = LOWER(?)"
            params.append(course_code.strip())

        query += " ORDER BY cs.section_code ASC"

        rows = conn.execute(query, params).fetchall()
        return [_format_section_row(row) for row in rows]
    finally:
        if should_close:
            conn.close()


def get_section_detail(
    db: Union[sqlite3.Connection, DatabaseManager],
    section_id: int,
) -> Optional[Dict[str, Any]]:
    conn, should_close = _resolve_connection(db)
    try:
        row = conn.execute(
            """
            SELECT
                cs.id, cs.section_code, cs.course_id,
                c.course_code, c.course_name, c.credits, c.department,
                cs.semester, cs.max_capacity, cs.enrolled_count,
                cs.day_of_week, cs.start_period, cs.end_period,
                cs.schedule, cs.room, cs.lecturer, cs.status
            FROM class_sections cs
            JOIN courses c ON cs.course_id = c.id
            WHERE cs.id = ?
            """,
            (section_id,),
        ).fetchone()

        if row is None:
            return None
        return _format_section_row(row)
    finally:
        if should_close:
            conn.close()


def create_section(
    db: Union[sqlite3.Connection, DatabaseManager],
    course_id: int,
    section_code: str,
    max_capacity: int,
    day: Union[int, str],
    start: int,
    end: int,
    room: str,
    lecturer: str,
    semester: str = "2026-1",
    status: str = "OPEN",
) -> Dict[str, Any]:
    if max_capacity <= 0:
        raise ValueError("Sĩ số tối đa (max_capacity) phải lớn hơn 0.")
    day_num, day_label = _normalize_day(day)
    if start < 1 or end < start:
        raise ValueError("Tiết học không hợp lệ (start >= 1 và end >= start).")
    if not section_code.strip() or not room.strip() or not lecturer.strip():
        raise ValueError("Mã lớp, phòng học và giảng viên không được để trống.")

    schedule_str = f"{day_label} (Tiết {start}-{end})"

    conn, should_close = _resolve_connection(db)
    try:
        course = conn.execute("SELECT id FROM courses WHERE id = ?", (course_id,)).fetchone()
        if course is None:
            raise ValueError(f"Môn học với id={course_id} không tồn tại.")

        try:
            cursor = conn.execute(
                """
                INSERT INTO class_sections
                (section_code, course_id, semester, max_capacity, enrolled_count,
                 day_of_week, start_period, end_period, schedule, room, lecturer, status)
                VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    section_code.strip(),
                    course_id,
                    semester.strip(),
                    max_capacity,
                    day_num,
                    start,
                    end,
                    schedule_str,
                    room.strip(),
                    lecturer.strip(),
                    status,
                ),
            )
            if not conn.in_transaction:
                conn.commit()
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Không thể tạo lớp học phần '{section_code}': {exc}") from exc

        new_id = cursor.lastrowid
        assert new_id is not None
        detail = get_section_detail(conn, new_id)
        assert detail is not None
        return detail
    finally:
        if should_close:
            conn.close()


def update_section_capacity(
    db: Union[sqlite3.Connection, DatabaseManager],
    section_id: int,
    new_capacity: int,
) -> Dict[str, Any]:
    if new_capacity <= 0:
        raise ValueError("Sĩ số tối đa mới phải lớn hơn 0.")

    conn, should_close = _resolve_connection(db)
    try:
        row = conn.execute(
            "SELECT id, enrolled_count FROM class_sections WHERE id = ?",
            (section_id,),
        ).fetchone()

        if row is None:
            raise ValueError(f"Không tìm thấy lớp học phần với id={section_id}.")

        enrolled_count = int(row["enrolled_count"])
        if new_capacity < enrolled_count:
            raise ValueError(
                f"Không thể giảm sĩ số tối đa ({new_capacity}) thấp hơn số sinh viên đã đăng ký ({enrolled_count})."
            )

        new_status = "FULL" if new_capacity == enrolled_count else "OPEN"
        conn.execute(
            "UPDATE class_sections SET max_capacity = ?, status = ? WHERE id = ?",
            (new_capacity, new_status, section_id),
        )
        if not conn.in_transaction:
            conn.commit()

        updated = get_section_detail(conn, section_id)
        assert updated is not None
        return updated
    finally:
        if should_close:
            conn.close()