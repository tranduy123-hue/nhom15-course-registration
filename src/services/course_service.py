from typing import Any, Optional, Union
import sqlite3


_DAY_LABELS: dict[int, str] = {
    2: "Thứ 2",
    3: "Thứ 3",
    4: "Thứ 4",
    5: "Thứ 5",
    6: "Thứ 6",
    7: "Thứ 7",
    8: "Chủ nhật",
}

_DAY_FROM_TEXT: dict[str, int] = {
    "2": 2,
    "thứ 2": 2,
    "thu 2": 2,
    "t2": 2,
    "monday": 2,
    "3": 3,
    "thứ 3": 3,
    "thu 3": 3,
    "t3": 3,
    "tuesday": 3,
    "4": 4,
    "thứ 4": 4,
    "thu 4": 4,
    "t4": 4,
    "wednesday": 4,
    "5": 5,
    "thứ 5": 5,
    "thu 5": 5,
    "t5": 5,
    "thursday": 5,
    "6": 6,
    "thứ 6": 6,
    "thu 6": 6,
    "t6": 6,
    "friday": 6,
    "7": 7,
    "thứ 7": 7,
    "thu 7": 7,
    "t7": 7,
    "saturday": 7,
    "8": 8,
    "cn": 8,
    "chủ nhật": 8,
    "chu nhat": 8,
    "sunday": 8,
}


def _get_conn(db: Any) -> tuple[sqlite3.Connection, bool]:
    """Hỗ trợ truyền vào DatabaseManager hoặc sqlite3.Connection trực tiếp."""
    if hasattr(db, "get_connection"):
def _resolve_connection(
    db: Union[sqlite3.Connection, DatabaseManager]
) -> tuple[sqlite3.Connection, bool]:
    if isinstance(db, DatabaseManager):
        return db.get_connection(), True
    return db, False


def _parse_day_of_week(day: Union[int, str]) -> int:
    """Chuẩn hóa thứ trong tuần (2..8 hoặc chuỗi mô tả) về số nguyên 2..8."""
    if isinstance(day, int):
        day_num = day
    else:
        key = str(day).strip().lower()
        if key not in _DAY_FROM_TEXT:
            raise ValueError(f"Thứ trong tuần không hợp lệ: {day}")
        day_num = _DAY_FROM_TEXT[key]

    if not (2 <= day_num <= 8):
        raise ValueError(f"Thứ trong tuần phải nằm trong khoảng 2..8: {day_num}")
    return day_num


def _format_schedule(day_of_week: int, start_period: int, end_period: int) -> str:
    day_label = _DAY_LABELS.get(int(day_of_week), f"Thứ {day_of_week}")
    return f"{day_label} (Tiết {start_period}-{end_period})"


def _format_section_row(row: sqlite3.Row) -> dict[str, Any]:
    """Chuẩn hóa thông tin lớp học phần và tính toán chỗ trống, trạng thái đầy."""
    max_capacity = int(row["max_capacity"])
    enrolled_count = int(row["enrolled_count"])
    remaining_slots = max(0, max_capacity - enrolled_count)
    day_of_week = int(row["day_of_week"])
    start_period = int(row["start_period"])
    end_period = int(row["end_period"])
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
        "schedule": _format_schedule(day_of_week, start_period, end_period),
        "room": row["room"],
        "max_capacity": max_capacity,
        "enrolled_count": enrolled_count,
        "remaining_slots": remaining_slots,
        "is_full": remaining_slots == 0,
        "status": "FULL" if remaining_slots == 0 else "OPEN",
        "day_of_week": row["day_of_week"],
        "start_period": row["start_period"],
        "end_period": row["end_period"],
        "schedule": schedule_text,
        "room": row["room"],
        "lecturer": row["lecturer"],
        "status": row["status"],
    }


def search_courses(db: Any, keyword: str) -> list[dict[str, Any]]:
    """
    Tìm kiếm danh mục môn học theo mã môn hoặc tên môn (gần đúng, không phân biệt hoa/thường).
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
    Lấy danh sách các lớp học phần đang mở theo học kỳ và tùy chọn lọc theo khoa, mã học phần.
    """
    conn, should_close = _get_conn(db)
    try:
        query = """
            SELECT
                cs.id,
                cs.section_code,
                cs.course_id,
                c.course_code,
                c.course_name,
                c.credits,
                c.department,
                cs.semester,
                cs.lecturer,
                cs.day_of_week,
                cs.start_period,
                cs.end_period,
                cs.room,
                cs.max_capacity,
                cs.enrolled_count
            FROM class_sections cs
            JOIN courses c ON cs.course_id = c.id
            WHERE cs.semester = ?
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
    Truy vấn thông tin chi tiết một lớp học phần theo section_id.
    Trả về None nếu không tìm thấy.
    """
    conn, should_close = _get_conn(db)
    try:
        cursor = conn.execute(
            """
            SELECT
                cs.id,
                cs.section_code,
                cs.course_id,
                c.course_code,
                c.course_name,
                c.credits,
                c.department,
                cs.semester,
                cs.lecturer,
                cs.day_of_week,
                cs.start_period,
                cs.end_period,
                cs.room,
                cs.max_capacity,
                cs.enrolled_count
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
    Mở một lớp học phần mới với thông tin giảng viên, phòng học, lịch học và sĩ số tối đa.
    """
    status: str = "OPEN",
) -> Dict[str, Any]:
    if max_capacity <= 0:
        raise ValueError("Sĩ số tối đa (max_capacity) phải lớn hơn 0.")
    if start <= 0 or end < start:
        raise ValueError("Tiết bắt đầu và tiết kết thúc không hợp lệ.")

    day_of_week = _parse_day_of_week(day)
    clean_code = section_code.strip()
    clean_room = room.strip()
    clean_lecturer = lecturer.strip()
    clean_semester = semester.strip()
    schedule_str = f"{day_label} (Tiết {start}-{end})"

    conn, should_close = _get_conn(db)
    try:
        course_row = conn.execute(
            "SELECT id FROM courses WHERE id = ?", (course_id,)
        ).fetchone()
        if course_row is None:
            raise ValueError(f"Không tìm thấy môn học với course_id={course_id}.")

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
                room,
                lecturer
            )
            VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
            """,
            (
                clean_code,
                course_id,
                clean_semester,
                max_capacity,
                day_of_week,
                start,
                end,
                clean_room,
                clean_lecturer,
            ),
        )
        conn.commit()
        new_section_id = cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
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

    detail = get_section_detail(db, new_section_id)
    assert detail is not None
    return detail


def update_section_capacity(
    db: Any, section_id: int, new_capacity: int
) -> dict[str, Any]:
    """
    Điều chỉnh sĩ số tối đa của lớp học phần.
    Chặn cập nhật nếu new_capacity nhỏ hơn số sinh viên đã đăng ký (enrolled_count).
    """
    if new_capacity <= 0:
        raise ValueError("Sĩ số tối đa mới phải lớn hơn 0.")

    conn, should_close = _get_conn(db)
    try:
        row = conn.execute(
            "SELECT id, enrolled_count FROM class_sections WHERE id = ?",
            (section_id,),
        ).fetchone()

        if row is None:
            raise ValueError(f"Không tìm thấy lớp học phần với section_id={section_id}.")

        enrolled_count = int(row["enrolled_count"])
        if new_capacity < enrolled_count:
            raise ValueError(
                f"Không thể giảm sĩ số tối đa ({new_capacity}) thấp hơn số sinh viên đã đăng ký ({enrolled_count})."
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
            conn.close()
