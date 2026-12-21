import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional, Union

from src.services.auth_service import hash_password


SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_code TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    major TEXT NOT NULL,
    academic_year INTEGER NOT NULL CHECK (academic_year >= 1),
    class_group TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('STUDENT', 'ADMIN', 'ACADEMIC_AFFAIR')),
    full_name TEXT NOT NULL DEFAULT '',
    student_code TEXT,
    student_id INTEGER UNIQUE,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_code TEXT NOT NULL UNIQUE,
    course_name TEXT NOT NULL,
    credits INTEGER NOT NULL CHECK (credits > 0),
    department TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prerequisites (
    course_id INTEGER NOT NULL,
    prerequisite_course_id INTEGER NOT NULL,
    PRIMARY KEY (course_id, prerequisite_course_id),
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
    FOREIGN KEY (prerequisite_course_id) REFERENCES courses(id) ON DELETE RESTRICT,
    CHECK (course_id <> prerequisite_course_id)
);

CREATE TABLE IF NOT EXISTS class_sections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    section_code TEXT NOT NULL UNIQUE,
    course_id INTEGER NOT NULL,
    semester TEXT NOT NULL,
    max_capacity INTEGER NOT NULL CHECK (max_capacity > 0),
    enrolled_count INTEGER NOT NULL DEFAULT 0 CHECK (enrolled_count >= 0 AND enrolled_count <= max_capacity),
    day_of_week INTEGER DEFAULT NULL CHECK (day_of_week IS NULL OR day_of_week BETWEEN 2 AND 8),
    start_period INTEGER DEFAULT NULL CHECK (start_period IS NULL OR start_period >= 1),
    end_period INTEGER DEFAULT NULL CHECK (end_period IS NULL OR start_period IS NULL OR end_period >= start_period),
    schedule TEXT NOT NULL DEFAULT '',
    room TEXT NOT NULL,
    lecturer TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'FULL', 'CLOSED', 'CANCELLED')),
    version INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS enrollments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    section_id INTEGER NOT NULL,
    registered_at TEXT NOT NULL DEFAULT (datetime('now')),
    status TEXT NOT NULL DEFAULT 'REGISTERED' CHECK (status IN ('REGISTERED', 'ENROLLED', 'CANCELLED', 'COMPLETED')),
    UNIQUE (student_id, section_id),
    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    FOREIGN KEY (section_id) REFERENCES class_sections(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS academic_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    grade REAL NOT NULL CHECK (grade >= 0.0 AND grade <= 10.0),
    is_passed INTEGER NOT NULL CHECK (is_passed IN (0, 1)),
    UNIQUE (student_id, course_id),
    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS registration_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    is_open INTEGER NOT NULL DEFAULT 1 CHECK (is_open IN (0, 1)),
    start_time TEXT,
    end_time TEXT,
    updated_by TEXT,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
 """

def _hash_password(raw_password: str) -> str:
    return hash_password(raw_password)


def ensure_schema_upgrades(conn: sqlite3.Connection) -> None:
    section_cols = {row[1] for row in conn.execute("PRAGMA table_info(class_sections)")}
    if section_cols and "version" not in section_cols:
        try:
            conn.execute("ALTER TABLE class_sections ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
        except sqlite3.OperationalError as exc:  # kết nối khác vừa thêm cột
            if "duplicate column" not in str(exc):
                raise
    """Nâng cấp CSDL cũ: thêm cột ``students.class_group`` (Lớp sinh hoạt, AC8.1) nếu thiếu.

    ``CREATE TABLE IF NOT EXISTS`` không sửa bảng đã tồn tại nên cần ALTER riêng. Gọi nhiều
    lần vẫn an toàn.
    """
    cols = {row[1] for row in conn.execute("PRAGMA table_info(students)")}
    if cols and "class_group" not in cols:
        conn.execute("ALTER TABLE students ADD COLUMN class_group TEXT NOT NULL DEFAULT ''")
        conn.commit()


class DatabaseManager:
    def __init__(self, db_path: Union[str, Path] = "course_registration.db") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def transaction(
        self, conn: Optional[sqlite3.Connection] = None
    ) -> Generator[sqlite3.Connection, None, None]:
        owns_conn = conn is None
        connection = self.get_connection() if owns_conn else conn
        try:
            connection.execute("BEGIN IMMEDIATE;")
            yield connection
            connection.execute("COMMIT;")
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK;")
            raise
        finally:
            if owns_conn:
                connection.close()

    def init_schema(self, conn: Optional[sqlite3.Connection] = None) -> None:
        owns_conn = conn is None
        connection = self.get_connection() if owns_conn else conn
        try:
            connection.executescript(SCHEMA_DDL)
            ensure_schema_upgrades(connection)
            connection.execute("PRAGMA foreign_keys = ON;")
            connection.execute(
                "INSERT OR IGNORE INTO registration_settings (id, is_open, start_time, end_time) VALUES (1, 1, NULL, NULL)"
            )
            connection.commit()
        finally:
            if owns_conn:
                connection.close()
              

def seed_sample_data(db: Union[sqlite3.Connection, DatabaseManager]) -> None:
    """Nạp dữ liệu mẫu idempotent cho sinh viên, admin, môn học, tiên quyết và lớp học phần."""
    owns_conn = isinstance(db, DatabaseManager)
    conn = db.get_connection() if owns_conn else db

    try:
        conn.execute("BEGIN IMMEDIATE;")

        conn.executemany(
            """
            INSERT OR IGNORE INTO students
                (id, student_code, full_name, email, major, academic_year, class_group)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "25S1020032", "Phan Văn Hào", "25s1020032@hueuni.edu.vn", "Sư phạm Tin học", 2, "Sư phạm Tin học K25A"),
                (2, "25S1020045", "Nguyễn Thị Minh Anh", "25s1020045@hueuni.edu.vn", "Sư phạm Tin học", 2, "Sư phạm Tin học K25B"),
            ],
        )
        # Dữ liệu đã có (tạo trước khi có cột Lớp sinh hoạt): chỉ điền khi còn trống.
        conn.executemany(
            "UPDATE students SET class_group = ? WHERE student_code = ? AND class_group = ''",
            [("Sư phạm Tin học K25A", "25S1020032"), ("Sư phạm Tin học K25B", "25S1020045")],
        )

        conn.executemany(
            """
            INSERT OR IGNORE INTO users
                (id, username, password_hash, role, full_name, student_code, student_id, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "admin", _hash_password("admin123"), "ADMIN", "Quản Trị Viên", None, None, 1),
                (2, "25s1020032", _hash_password("student123"), "STUDENT", "Phan Văn Hào", "25S1020032", 1, 1),
                (3, "25s1020045", _hash_password("student123"), "STUDENT", "Nguyễn Thị Minh Anh", "25S1020045", 2, 1),
                (None, "giaovu", _hash_password("giaovu123"), "ACADEMIC_AFFAIR", "Giáo Vụ", None, None, 1),
            ],
        )

        conn.executemany(
            """
            INSERT OR IGNORE INTO courses (id, course_code, course_name, credits, department)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (1, "TIN101", "Cơ sở lập trình", 3, "Khoa Tin học"),
                (2, "TIN201", "Cấu trúc dữ liệu và Giải thuật", 3, "Khoa Tin học"),
                (3, "TIN202", "Cơ sở dữ liệu", 3, "Khoa Tin học"),
                (4, "TIN301", "Nhập môn Công nghệ phần mềm", 3, "Khoa Tin học"),
                (5, "TOAN101", "Đại số tuyến tính", 3, "Khoa Toán"),
            ],
        )

        conn.executemany(
            """
            INSERT OR IGNORE INTO prerequisites (course_id, prerequisite_course_id)
            VALUES (?, ?)
            """,
            [
                (2, 1),
                (4, 2),
                (4, 3),
            ],
        )

        new_demo = conn.execute("SELECT 1 FROM class_sections LIMIT 1").fetchone() is None
        conn.executemany(
            """
            INSERT OR IGNORE INTO class_sections
            (id, section_code, course_id, semester, max_capacity, enrolled_count,
             day_of_week, start_period, end_period, schedule, room, lecturer, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "TIN101.01", 1, "2026-1", 45, 0, 2, 1, 3, "Thứ 2 (Tiết 1-3)", "A101", "TS. Nguyễn Văn A", "OPEN"),
                (2, "TIN201.01", 2, "2026-1", 40, 0, 3, 4, 6, "Thứ 3 (Tiết 4-6)", "B202", "ThS. Trần Thị B", "OPEN"),
                (3, "TIN202.01", 3, "2026-1", 1, 0, 4, 1, 3, "Thứ 4 (Tiết 1-3)", "PM01", "TS. Lê Hoàng C", "OPEN"),
                (4, "TIN301.01", 4, "2026-1", 40, 0, 5, 7, 9, "Thứ 5 (Tiết 7-9)", "A204", "PGS.TS Phạm D", "OPEN"),
                (5, "TOAN101.01", 5, "2026-1", 50, 0, 6, 1, 3, "Thứ 6 (Tiết 1-3)", "C301", "TS. Võ Thị E", "OPEN"),
            ],
        )

        # A full demo section needs a real enrollment. Never restore a cancelled seat.
        if new_demo:
            conn.execute("""
                INSERT INTO enrollments (student_id, section_id, status)
                SELECT s.id, cs.id, 'ENROLLED' FROM students s CROSS JOIN class_sections cs
                WHERE s.student_code = '25S1020045' AND cs.section_code = 'TIN202.01'
            """)

        # Older demo databases started with counters but no matching enrollments.
        # Sĩ số luôn tính lại từ tập đăng ký còn hiệu lực (cùng tập mà báo cáo dùng), cho MỌI
        # lớp học phần; giữ nguyên sức chứa và trạng thái CLOSED/CANCELLED. Nạp lại nhiều lần
        # vẫn giữ đúng đăng ký/hủy của người dùng vì không ghi đè enrollments.
        conn.execute("""
            WITH counts AS (
                SELECT cs.id, COUNT(e.id) AS total
                FROM class_sections cs
                LEFT JOIN enrollments e ON e.section_id = cs.id
                    AND e.status IN ('ENROLLED', 'REGISTERED')
                GROUP BY cs.id
            )
            UPDATE class_sections SET
                enrolled_count = counts.total,
                status = CASE
                    WHEN status IN ('CLOSED', 'CANCELLED') THEN status
                    WHEN counts.total = max_capacity THEN 'FULL'
                    ELSE 'OPEN' END
            FROM counts WHERE class_sections.id = counts.id
              AND counts.total <= class_sections.max_capacity
        """)

        conn.executemany(
            """
            INSERT OR IGNORE INTO academic_records (id, student_id, course_id, grade, is_passed)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (1, 1, 1, 8.5, 1),
            ],
        )

        conn.execute("COMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise
    finally:
        if owns_conn:
            conn.close()
