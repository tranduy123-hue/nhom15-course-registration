from typing import Any, Optional, Union
import sqlite3


_DAY_LABELS: dict[int, str] = {
    2: "Th\u1ee9 2",
    3: "Th\u1ee9 3",
    4: "Th\u1ee9 4",
    5: "Th\u1ee9 5",
    6: "Th\u1ee9 6",
    7: "Th\u1ee9 7",
    8: "Ch\u1ee7 nh\u1eadt",
}



_DAY_FROM_TEXT: dict[str, int] = {
    "2": 2,
    "th? 2": 2,
    "thu 2": 2,
    "t2": 2,
    "monday": 2,
    "3": 3,
    "th? 3": 3,
    "thu 3": 3,
    "t3": 3,
    "tuesday": 3,
    "4": 4,
    "th? 4": 4,
    "thu 4": 4,
    "t4": 4,
    "wednesday": 4,
    "5": 5,
    "th? 5": 5,
    "thu 5": 5,
    "t5": 5,
    "thursday": 5,
    "6": 6,
    "th? 6": 6,
    "thu 6": 6,
    "t6": 6,
    "friday": 6,
    "7": 7,
    "th? 7": 7,
    "thu 7": 7,
    "t7": 7,
    "saturday": 7,
    "8": 8,
    "cn": 8,
    "ch? nh?t": 8,
    "chu nhat": 8,
    "sunday": 8,
}


def _get_conn(db: Any) -> tuple[sqlite3.Connection, bool]:
    """H? tr? truy?n vào DatabaseManager ho?c sqlite3.Connection tr?c ti?p."""
    if hasattr(db, "get_connection"):
        return db.get_connection(), True
    return db, False


def _parse_day_of_week(day: Union[int, str]) -> int:
    """Chuẩn hóa thứ trong tuần (2..8 hoặc chuỗi mô tả) về số nguyên 2..8."""
    if isinstance(day, int):
        day_num = day
    else:
        raw = str(day).strip().lower()
        extra_map = {
            "2": 2, "t2": 2, "thu 2": 2, "th\u1ee9 2": 2, "monday": 2,
            "3": 3, "t3": 3, "thu 3": 3, "th\u1ee9 3": 3, "tuesday": 3,
            "4": 4, "t4": 4, "thu 4": 4, "th\u1ee9 4": 4, "wednesday": 4,
            "5": 5, "t5": 5, "thu 5": 5, "th\u1ee9 5": 5, "thursday": 5,
            "6": 6, "t6": 6, "thu 6": 6, "th\u1ee9 6": 6, "friday": 6,
            "7": 7, "t7": 7, "thu 7": 7, "th\u1ee9 7": 7, "saturday": 7,
            "8": 8, "cn": 8, "chu nhat": 8, "ch\u1ee7 nh\u1eadt": 8, "sunday": 8,
        }
        if raw in _DAY_FROM_TEXT:
            day_num = _DAY_FROM_TEXT[raw]
        elif raw in extra_map:
            day_num = extra_map[raw]
        else:
            digits = "".join(ch for ch in raw if ch.isdigit())
            if not digits:
                raise ValueError(f"Th\u1ee9 trong tu\u1ea7n không h\u1ee3p l\u1ec7: {day}")
            day_num = int(digits)

    if not (2 <= day_num <= 8):
        raise ValueError(f"Th\u1ee9 trong tu\u1ea7n ph\u1ea3i n\u1eb1m trong kho\u1ea3ng 2..8: {day_num}")
    return day_num


def _format_schedule(day_of_week: int, start_period: int, end_period: int) -> str:
    day_num = int(day_of_week)
    default_day = "Ch\u1ee7 nh\u1eadt" if day_num == 8 else f"Th\u1ee9 {day_num}"
    day_label = _DAY_LABELS.get(day_num, default_day)
    return f"{day_label} (Ti\u1ebft {start_period}-{end_period})"


def _row_get(row: sqlite3.Row, key: str, default: Any = None) -> Any:
    try:
        return row[key]
    except (KeyError, IndexError):
        return default


def _format_section_row(row: sqlite3.Row) -> dict[str, Any]:
    """Chuẩn hóa thông tin lớp học phần và tính toán chỗ trống, trạng thái đầy."""
    max_capacity = int(row["max_capacity"])
    enrolled_count = int(row["enrolled_count"])
    remaining_slots = max(0, max_capacity - enrolled_count)
    raw_day = _row_get(row, "day_of_week")
    raw_start = _row_get(row, "start_period")
    raw_end = _row_get(row, "end_period")
    day_of_week = int(raw_day) if raw_day is not None else 2
    start_period = int(raw_start) if raw_start is not None else 1
    end_period = int(raw_end) if raw_end is not None else 1
    raw_schedule = _row_get(row, "schedule")
    if raw_schedule:
        schedule_text = raw_schedule
    elif raw_day is not None and raw_start is not None and raw_end is not None:
        schedule_text = _format_schedule(day_of_week, start_period, end_period)
    else:
        schedule_text = ""
    raw_status = _row_get(row, "status")
    status_text = raw_status if raw_status else ("FULL" if remaining_slots == 0 else "OPEN")

    return {
        "section_id": row["id"],
        "section_code": row["section_code"],
        "course_id": row["course_id"],
        "course_code": row["course_code"],
        "course_name": row["course_name"],
        "credits": row["credits"],
        "department": row["department"],
        "semester": row["semester"],
        "lecturer": row["lecturer"],
        "day_of_week": day_of_week,
        "start_period": start_period,
        "end_period": end_period,
        "schedule": schedule_text,
        "room": row["room"],
        "max_capacity": max_capacity,
        "enrolled_count": enrolled_count,
        "remaining_slots": remaining_slots,
        "is_full": remaining_slots == 0,
        "status": status_text,
    }


def search_courses(db: Any, keyword: str) -> list[dict[str, Any]]:
    """
    Tìm ki?m danh m?c môn h?c theo ma môn ho?c tên môn (g?n dúng, không phân bi?t hoa/thu?ng).
    """
    conn, should_close = _get_conn(db)
    try:
        clean_kw = (keyword or "").strip().lower()
        if not clean_kw:
            cursor = conn.execute(
                """
                SELECT id, course_code, course_name, credits, department
                FROM courses
                ORDER BY course_code ASC
                """
            )
        else:
            pattern = f"%{clean_kw}%"
            cursor = conn.execute(
                """
                SELECT id, course_code, course_name, credits, department
                FROM courses
                WHERE LOWER(course_code) LIKE ? OR LOWER(course_name) LIKE ?
                ORDER BY course_code ASC
                """,
                (pattern, pattern),
            )
        return [dict(row) for row in cursor.fetchall()]
    finally:
        if should_close:
            conn.close()


def get_open_sections(
    db: Any,
    semester: str,
    department: Optional[str] = None,
    course_code: Optional[str] = None,
) -> list[dict[str, Any]]:
    """
    L?y danh sách các l?p h?c ph?n dang m? theo h?c k? và tùy ch?n l?c theo khoa, ma h?c ph?n.
    """
    conn, should_close = _get_conn(db)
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
        params: list[Any] = [semester.strip()]

        if department and department.strip():
            query += " AND LOWER(c.department) = ?"
            params.append(department.strip().lower())

        if course_code and course_code.strip():
            query += " AND LOWER(c.course_code) = ?"
            params.append(course_code.strip().lower())

        query += " ORDER BY c.course_code ASC, cs.section_code ASC"

        cursor = conn.execute(query, params)
        return [_format_section_row(row) for row in cursor.fetchall()]
    finally:
        if should_close:
            conn.close()


def get_section_detail(db: Any, section_id: int) -> Optional[dict[str, Any]]:
    """
    Truy v?n thông tin chi ti?t m?t l?p h?c ph?n theo section_id.
    Tr? v? None n?u không tìm th?y.
    """
    conn, should_close = _get_conn(db)
    try:
        cursor = conn.execute(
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
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return _format_section_row(row)
    finally:
        if should_close:
            conn.close()


def create_section(
    db: Any,
    course_id: int,
    section_code: str,
    max_capacity: int,
    day: Union[int, str],
    start: int,
    end: int,
    room: str,
    lecturer: str,
    semester: str = "2026-1",
) -> dict[str, Any]:
    """
    M? m?t l?p h?c ph?n m?i v?i thông tin gi?ng viên, phòng h?c, l?ch h?c và si s? t?i da.
    """
    if max_capacity <= 0:
        raise ValueError("Si s? t?i da (max_capacity) ph?i l?n hon 0.")
    if start <= 0 or end < start:
        raise ValueError("Ti?t b?t d?u và ti?t k?t thúc không h?p l?.")

    day_of_week = _parse_day_of_week(day)
    clean_code = section_code.strip()
    clean_room = room.strip()
    clean_lecturer = lecturer.strip()
    clean_semester = semester.strip()
    schedule_str = _format_schedule(day_of_week, start, end)

    conn, should_close = _get_conn(db)
    try:
        course_row = conn.execute(
            "SELECT id FROM courses WHERE id = ?", (course_id,)
        ).fetchone()
        if course_row is None:
            raise ValueError(f"Không tìm th?y môn h?c v?i course_id={course_id}.")

        cursor = conn.execute(
            """
            INSERT INTO class_sections (
                section_code,
                course_id,
                semester,
                max_capacity,
                enrolled_count,
                day_of_week,
                start_period,
                end_period,
                schedule,
                room,
                lecturer,
                status
            )
            VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, 'OPEN')
            """,
            (
                clean_code,
                course_id,
                clean_semester,
                max_capacity,
                day_of_week,
                start,
                end,
                schedule_str,
                clean_room,
                clean_lecturer,
            ),
        )
        conn.commit()
        new_section_id = cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        if should_close:
            conn.close()

    assert new_section_id is not None
    detail = get_section_detail(db, new_section_id)
    assert detail is not None
    return detail


def update_section_capacity(
    db: Any, section_id: int, new_capacity: int
) -> dict[str, Any]:
    """
    Di?u ch?nh si s? t?i da c?a l?p h?c ph?n.
    Ch?n c?p nh?t n?u new_capacity nh? hon s? sinh viên \u0111\u00e3 \u0111\u0103ng k\u00fd (enrolled_count).
    """
    if new_capacity <= 0:
        raise ValueError("Si s? t?i da m?i ph?i l?n hon 0.")

    conn, should_close = _get_conn(db)
    try:
        row = conn.execute(
            "SELECT id, enrolled_count FROM class_sections WHERE id = ?",
            (section_id,),
        ).fetchone()

        if row is None:
            raise ValueError(f"Không tìm th?y l?p h?c ph?n v?i section_id={section_id}.")

        enrolled_count = int(row["enrolled_count"])
        if new_capacity < enrolled_count:
            raise ValueError(
                f"Không th? gi?m si s? t?i da ({new_capacity}) th?p hon s? sinh viên \u0111\u00e3 \u0111\u0103ng k\u00fd ({enrolled_count})."
            )

        conn.execute(
            "UPDATE class_sections SET max_capacity = ? WHERE id = ?",
            (new_capacity, section_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        if should_close:
            conn.close()

    detail = get_section_detail(db, section_id)
    assert detail is not None
    return detail
