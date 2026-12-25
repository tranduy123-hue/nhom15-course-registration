import re
from datetime import datetime, timezone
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


class AdminError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def _check_version(row: sqlite3.Row, version: Optional[int]) -> None:
    if row["status"] == "CANCELLED":
        raise AdminError(404, "Lớp học phần đã bị xóa.")
    if version is not None and version != row["version"]:
        raise AdminError(409, "Lớp đã được người khác sửa. Hãy tải lại rồi thử lại.")


def _get_conn(db: Any) -> tuple[sqlite3.Connection, bool]:
    """Hỗ trợ truyền vào DatabaseManager hoặc sqlite3.Connection trực tiếp."""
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
            "2": 2, "t2": 2, "thu 2": 2, "thứ 2": 2, "monday": 2,
            "3": 3, "t3": 3, "thu 3": 3, "thứ 3": 3, "tuesday": 3,
            "4": 4, "t4": 4, "thu 4": 4, "thứ 4": 4, "wednesday": 4,
            "5": 5, "t5": 5, "thu 5": 5, "thứ 5": 5, "thursday": 5,
            "6": 6, "t6": 6, "thu 6": 6, "thứ 6": 6, "friday": 6,
            "7": 7, "t7": 7, "thu 7": 7, "thứ 7": 7, "saturday": 7,
            "8": 8, "cn": 8, "chu nhat": 8, "chủ nhật": 8, "sunday": 8,
        }
        if raw in _DAY_FROM_TEXT:
            day_num = _DAY_FROM_TEXT[raw]
        elif raw in extra_map:
            day_num = extra_map[raw]
        else:
            digits = "".join(ch for ch in raw if ch.isdigit())
            if not digits:
                raise ValueError(f"Thứ trong tuần không hợp lệ: {day}")
            day_num = int(digits)

    if not (2 <= day_num <= 8):
        raise ValueError(f"Thứ trong tuần phải nằm trong khoảng 2..8: {day_num}")
    return day_num


def _format_schedule(day_of_week: int, start_period: int, end_period: int) -> str:
    day_num = int(day_of_week)
    default_day = "Chủ nhật" if day_num == 8 else f"Thứ {day_num}"
    day_label = _DAY_LABELS.get(day_num, default_day)
    return f"{day_label} (Tiết {start_period}-{end_period})"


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
        "version": _row_get(row, "version", 1),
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
    course_code: Optional[str] = None, study_year=None) -> list[dict[str, Any]]:
    """
    Lấy danh sách các lớp học phần đang mở theo học kỳ và tùy chọn lọc theo khoa, mã học phần.
    """
    conn, should_close = _get_conn(db)
    try:
        query = """
            SELECT
                cs.id, cs.section_code, cs.course_id,
                c.course_code, c.course_name, c.credits, c.department,
                cs.semester, cs.max_capacity, cs.enrolled_count,
                cs.day_of_week, cs.start_period, cs.end_period,
                cs.schedule, cs.room, cs.lecturer, cs.status, cs.version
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

        if study_year is not None:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(courses)")}
            if "study_year" in cols:
                query += " AND c.study_year = ?"
                params.append(study_year)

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
                cs.id, cs.section_code, cs.course_id,
                c.course_code, c.course_name, c.credits, c.department,
                cs.semester, cs.max_capacity, cs.enrolled_count,
                cs.day_of_week, cs.start_period, cs.end_period,
                cs.schedule, cs.room, cs.lecturer, cs.status, cs.version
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
    if max_capacity <= 0:
        raise ValueError("Sĩ số tối đa (max_capacity) phải lớn hơn 0.")
    if start <= 0 or end < start:
        raise ValueError("Tiết bắt đầu và tiết kết thúc không hợp lệ.")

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
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise AdminError(409, f"Mã lớp {clean_code} đã tồn tại (kể cả lớp đã xóa).") from exc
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
    Điều chỉnh sĩ số tối đa của lớp học phần.
    Chặn cập nhật nếu new_capacity nhỏ hơn số sinh viên đã đăng ký (enrolled_count).
    """
    if new_capacity <= 0:
        raise ValueError("Sĩ số tối đa mới phải lớn hơn 0.")

    conn, should_close = _get_conn(db)
    try:
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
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
            """UPDATE class_sections SET max_capacity = ?,
                   status = CASE WHEN status IN ('CLOSED', 'CANCELLED') THEN status
                                 WHEN enrolled_count = ? THEN 'FULL' ELSE 'OPEN' END
               WHERE id = ?""",
            (new_capacity, new_capacity, section_id),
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


def update_section_details(
    db: Any,
    section_id: int,
    room: Optional[str] = None,
    lecturer: Optional[str] = None,
    day: Optional[Union[int, str]] = None,
    start: Optional[int] = None,
    end: Optional[int] = None,
    schedule: Optional[str] = None,
    max_capacity: Optional[int] = None,
    status: Optional[str] = None,
    version: Optional[int] = None,
) -> dict[str, Any]:
    """
    Cập nhật thông tin lớp học phần (phòng, giảng viên, lịch học, trạng thái, sĩ số tối đa).
    Chặn giảm max_capacity thấp hơn enrolled_count (AC7.2).
    """
    conn, should_close = _get_conn(db)
    try:
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM class_sections WHERE id = ?", (section_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Không tìm thấy lớp học phần id={section_id}.")

        _check_version(row, version)
        enrolled_count = int(row["enrolled_count"])
        new_capacity = row["max_capacity"] if max_capacity is None else int(max_capacity)
        if new_capacity <= 0:
            raise ValueError("Sĩ số tối đa phải lớn hơn 0.")
        if new_capacity < enrolled_count:
            raise ValueError(
                f"Không thể giảm max_capacity ({new_capacity}) thấp hơn enrolled_count ({enrolled_count})."
            )

        new_room = row["room"] if room is None else room.strip()
        new_lecturer = row["lecturer"] if lecturer is None else lecturer.strip()
        new_status = row["status"] if status is None else status.strip().upper()

        if new_status in ("OPEN", "FULL"):
            new_status = "FULL" if new_capacity == enrolled_count else "OPEN"
        elif new_status not in ("CLOSED", "CANCELLED"):
            raise ValueError("Trạng thái lớp học phần không hợp lệ")

        if new_status == "CANCELLED" and enrolled_count:
            raise AdminError(409, "Không thể hủy/xóa lớp đang có sinh viên đăng ký.")

        # Thứ, tiết và chuỗi lịch luôn được ghi cùng nhau.
        if schedule is not None and day is None and start is None and end is None:
            match = re.fullmatch(r"\s*(Thứ [2-7]|Chủ nhật)\s*\(Tiết (\d+)\s*-\s*(\d+)\)\s*", schedule)
            if match:
                day, start, end = match[1], int(match[2]), int(match[3])
            elif schedule.strip() != row["schedule"]:
                raise ValueError("Lịch học phải có dạng 'Thứ 5 (Tiết 7-9)'.")
        new_day, new_start, new_end = row["day_of_week"], row["start_period"], row["end_period"]
        new_schedule = row["schedule"]
        if (day, start, end) != (None, None, None):
            new_day = new_day if day is None else _parse_day_of_week(day)
            new_start = new_start if start is None else start
            new_end = new_end if end is None else end
            if None in (new_day, new_start, new_end) or not 1 <= new_start <= new_end <= 15:
                raise ValueError("Tiết bắt đầu/kết thúc không hợp lệ.")
            new_schedule = _format_schedule(new_day, new_start, new_end)

        conn.execute(
            """
            UPDATE class_sections
            SET room = ?, lecturer = ?, day_of_week = ?, start_period = ?, end_period = ?,
                schedule = ?, max_capacity = ?, status = ?, version = version + 1
            WHERE id = ?
            """,
            (new_room, new_lecturer, new_day, new_start, new_end, new_schedule,
             new_capacity, new_status, section_id),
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


def get_registration_window(db: Any) -> dict[str, Any]:
    """Lấy trạng thái và khung thời gian mở/đóng cổng đăng ký hiện tại."""
    conn, should_close = _get_conn(db)
    try:
        # A read from inside a registration must never commit its write lock.
        in_transaction = conn.in_transaction
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS registration_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                is_open INTEGER NOT NULL DEFAULT 1,
                start_time TEXT,
                end_time TEXT,
                updated_by TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            "INSERT OR IGNORE INTO registration_settings (id, is_open) VALUES (1, 1)"
        )
        if not in_transaction:
            conn.commit()
        row = conn.execute(
            "SELECT id, is_open, start_time, end_time, updated_by, updated_at FROM registration_settings WHERE id = 1"
        ).fetchone()
        return {
            "is_open": bool(row[1]),
            "start_time": row[2],
            "end_time": row[3],
            "updated_by": row[4],
            "updated_at": row[5],
        }
    finally:
        if should_close:
            conn.close()


def _window_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def update_registration_window(
    db: Any,
    is_open: bool,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    updated_by: Optional[str] = None,
) -> dict[str, Any]:
    """Cập nhật cấu hình bật/tắt và thời gian mở/đóng cổng đăng ký (AC7.3)."""
    st = _window_time(start_time) if start_time else None
    et = _window_time(end_time) if end_time else None
    if st and et and et <= st:
        raise ValueError("Thời gian đóng cổng (end_time) phải sau thời gian mở cổng (start_time).")

    get_registration_window(db)
    conn, should_close = _get_conn(db)
    try:
        now_iso = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            UPDATE registration_settings
            SET is_open = ?, start_time = ?, end_time = ?, updated_by = ?, updated_at = ?
            WHERE id = 1
            """,
            (1 if is_open else 0, start_time, end_time, updated_by, now_iso),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        if should_close:
            conn.close()

    return get_registration_window(db)


def assert_registration_open(db: Any) -> None:
    """
    Kiểm tra cổng đăng ký có đang mở tại thời điểm hiện tại hay không.
    Ném PermissionError nếu cổng đang đóng hoặc ngoài khung giờ quy định.
    """
    cfg = get_registration_window(db)
    if not cfg["is_open"]:
        raise PermissionError("Cổng đăng ký học phần hiện đang ĐÓNG.")

    now = datetime.now(timezone.utc)
    if cfg["start_time"] and now < _window_time(cfg["start_time"]):
        raise PermissionError("Chưa đến thời gian mở cổng đăng ký học phần.")
    if cfg["end_time"] and now >= _window_time(cfg["end_time"]):
        raise PermissionError("Đã hết thời hạn đăng ký/hủy học phần.")


def list_admin_sections(db: sqlite3.Connection) -> list[dict[str, Any]]:
    """Mọi lớp chưa bị xóa (gồm cả lớp CLOSED)."""
    rows = db.execute(
        """SELECT cs.*, c.course_code, c.course_name, c.credits, c.department
           FROM class_sections cs JOIN courses c ON c.id = cs.course_id
           WHERE cs.status <> 'CANCELLED' ORDER BY cs.section_code"""
    ).fetchall()
    return [_format_section_row(row) for row in rows]


def delete_section(db: sqlite3.Connection, section_id: int, version: int) -> None:
    """Xóa mềm: giữ lịch sử đăng ký, và seed lại không làm lớp sống lại."""
    try:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM class_sections WHERE id = ?", (section_id,)).fetchone()
        if row is None:
            raise AdminError(404, "Không tìm thấy lớp học phần.")
        _check_version(row, version)
        if db.execute(
            "SELECT 1 FROM enrollments WHERE section_id = ? AND status IN ('ENROLLED','REGISTERED','COMPLETED')",
            (section_id,),
        ).fetchone():
            raise AdminError(409, "Không thể xóa lớp đang có sinh viên đăng ký.")
        db.execute("UPDATE class_sections SET status = 'CANCELLED', version = version + 1 WHERE id = ?", (section_id,))
        db.commit()
    except Exception:
        db.rollback()
        raise
