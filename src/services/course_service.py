import sqlite3
from typing import Any, Dict, List, Optional, Union
from src.services.connection import DatabaseManager
from datetime import datetime, timezone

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


def update_section_details(
    db: Any,
    section_id: int,
    room: Optional[str] = None,
    lecturer: Optional[str] = None,
    day: Optional[str] = None,
    start: Optional[int] = None,
    end: Optional[int] = None,
    schedule: Optional[str] = None,
    max_capacity: Optional[int] = None,
    status: Optional[str] = None,
) -> dict[str, Any]:
    """ 
     Cập nhật thông tin lớp học phần (phòng, giảng viên, lịch học, trạng thái, sĩ số tối đa).
    Chặn giảm max_capacity thấp hơn enrolled_count (AC7.2).
    """
    conn, should_close = _resolve_connection(db)
    try:
        row = conn.execute(
            "SELECT * FROM class_sections WHERE id = ?", (section_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Không tìm thấy lớp học phần id={section_id}.")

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

        if schedule is not None:
            new_schedule = schedule.strip()
        elif day is not None and start is not None and end is not None:
            if start <= 0 or end < start:
                raise ValueError("Tiết bắt đầu/kết thúc không hợp lệ.")
            new_schedule = f"{day.strip()} (Tiết {start}-{end})"
        else:
            new_schedule = row["schedule"]

        conn.execute(
            """
            UPDATE class_sections
            SET room = ?, lecturer = ?, schedule = ?, max_capacity = ?, status = ?
            WHERE id = ?
            """,
            (new_room, new_lecturer, new_schedule, new_capacity, new_status, section_id),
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
    conn, should_close = _resolve_connection(db)
    try:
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
        conn.commit()
        row = conn.execute(
            "SELECT id, is_open, start_time, end_time, updated_by, updated_at FROM registration_settings WHERE id = 1"
        ).fetchone()
        return {
            "is_open": bool(row["is_open"]),
            "start_time": row["start_time"],
            "end_time": row["end_time"],
            "updated_by": row["updated_by"],
            "updated_at": row["updated_at"],
        }
    finally:
        if should_close:
            conn.close()


def update_registration_window(
    db: Any,
    is_open: bool,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    updated_by: Optional[str] = None,
) -> dict[str, Any]:
    """Cập nhật cấu hình bật/tắt và thời gian mở/đóng cổng đăng ký (AC7.3)."""
    if start_time and end_time:
        st = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        et = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
        if et <= st:
            raise ValueError("Thời gian đóng cổng (end_time) phải sau thời gian mở cổng (start_time).")

    get_registration_window(db)
    conn, should_close = _resolve_connection(db)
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
    if cfg["start_time"]:
        st = datetime.fromisoformat(cfg["start_time"].replace("Z", "+00:00"))
        if st.tzinfo is None:
            st = st.replace(tzinfo=timezone.utc)
        if now < st:
            raise PermissionError("Chưa đến thời gian mở cổng đăng ký học phần.")

    if cfg["end_time"]:
        et = datetime.fromisoformat(cfg["end_time"].replace("Z", "+00:00"))
        if et.tzinfo is None:
            et = et.replace(tzinfo=timezone.utc)
        if now > et:
            raise PermissionError("Đã hết thời hạn đăng ký/hủy học phần.")