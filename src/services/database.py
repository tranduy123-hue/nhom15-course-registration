import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Union


SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_code TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    major TEXT NOT NULL,
    academic_year INTEGER NOT NULL CHECK (academic_year >= 2000)
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('STUDENT', 'ADMIN')),
    student_id INTEGER UNIQUE,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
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
    CHECK (course_id != prerequisite_course_id)
);

CREATE TABLE IF NOT EXISTS class_sections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    section_code TEXT NOT NULL,
    course_id INTEGER NOT NULL,
    semester TEXT NOT NULL,
    max_capacity INTEGER NOT NULL CHECK (max_capacity > 0),
    enrolled_count INTEGER NOT NULL DEFAULT 0 CHECK (enrolled_count >= 0 AND enrolled_count <= max_capacity),
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 2 AND 8),
    start_period INTEGER NOT NULL CHECK (start_period BETWEEN 1 AND 12),
    end_period INTEGER NOT NULL CHECK (end_period BETWEEN 1 AND 12 AND end_period >= start_period),
    room TEXT NOT NULL,
    lecturer TEXT NOT NULL,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT,
    UNIQUE (section_code, semester)
);

CREATE TABLE IF NOT EXISTS enrollments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    section_id INTEGER NOT NULL,
    registered_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'REGISTERED' CHECK (status IN ('REGISTERED', 'CANCELLED', 'COMPLETED')),
    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    FOREIGN KEY (section_id) REFERENCES class_sections(id) ON DELETE RESTRICT,
    UNIQUE (student_id, section_id)
);

CREATE TABLE IF NOT EXISTS academic_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    grade REAL NOT NULL CHECK (grade >= 0.0 AND grade <= 10.0),
    is_passed INTEGER NOT NULL CHECK (is_passed IN (0, 1)),
    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE RESTRICT,
    UNIQUE (student_id, course_id)
);
"""


class DatabaseManager:
    """Quản lý kết nối SQLite, khởi tạo schema và đảm bảo giao dịch ACID."""

    def __init__(self, db_path: Union[str, Path] = "course_registration.db") -> None:
        self.db_path = str(db_path)   
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
    def get_connection(self) -> sqlite3.Connection:
        """Tạo kết nối SQLite mới và luôn bật kiểm tra khóa ngoại."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager cung cấp giao dịch ACID (tự động COMMIT hoặc ROLLBACK)."""
        conn = self.get_connection()
        owns_conn = conn is None
        connection = self.get_connection() if owns_conn else conn
        try:
            conn.execute("BEGIN IMMEDIATE;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self, conn: sqlite3.Connection | None = None) -> None:
        """Khởi tạo toàn bộ 6 bảng quan hệ và các ràng buộc."""
        owns_conn = conn is None
        connection = self.get_connection() if owns_conn else conn
        try:
            connection.executescript(SCHEMA_DDL)
            connection.execute("PRAGMA foreign_keys = ON;")
        finally:
            if owns_conn:
                connection.close()
    def seed_sample_data(db: Union[sqlite3.Connection, DatabaseManager]) -> None:
        """
        Nạp dữ liệu mẫu idempotent (sinh viên, admin, môn học, tiên quyết, lớp học phần).
        Có thể gọi lặp lại nhiều lần mà không sinh bản ghi trùng lặp.
        """
        owns_conn = isinstance(db, DatabaseManager)
        conn = db.get_connection() if owns_conn else db

        try:
            # ... code nạp dữ liệu, thụt 8 space ...
            conn.commit()
        finally:
            if owns_conn:
                conn.close()
        # 1. Sinh viên mẫu
        conn.executemany(
            """
            INSERT OR IGNORE INTO students (id, student_code, full_name, email, major, academic_year)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "25S1020032", "Phan Văn Hào", "25s1020032@hueuni.edu.vn", "Sư phạm Tin học", 2),
                (2, "25S1020045", "Nguyễn Thị Minh Anh", "25s1020045@hueuni.edu.vn", "Sư phạm Tin học", 2),
            ],
        )

        # 2. Tài khoản người dùng (Student & Admin)
        conn.executemany(
            """
            INSERT OR IGNORE INTO users (id, username, password_hash, role, student_id, is_active)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "admin", "pbkdf2:sha256:admin123", "ADMIN", None, 1),
                (2, "25S1020032", "pbkdf2:sha256:student123", "STUDENT", 1, 1),
                (3, "25S1020045", "pbkdf2:sha256:student123", "STUDENT", 2, 1),
            ],
        )

        # 3. Danh mục môn học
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

        # 4. Môn học tiên quyết (TIN201 cần TIN101; TIN301 cần TIN201 và TIN202)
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

        # 5. Lớp học phần đang mở
        conn.executemany(
            """
            INSERT OR IGNORE INTO class_sections
            (id, section_code, course_id, semester, max_capacity, enrolled_count,
             day_of_week, start_period, end_period, schedule, room, lecturer, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "TIN101.01", 1, "2026-1", 45, 20, 2, 1, 3, "Thứ 2 (Tiết 1-3)", "A101", "TS. Nguyễn Văn A", "OPEN"),
                (2, "TIN201.01", 2, "2026-1", 40, 38, 3, 4, 6, "Thứ 3 (Tiết 4-6)", "B202", "ThS. Trần Thị B", "OPEN"),
                (3, "TIN202.01", 3, "2026-1", 35, 35, 4, 1, 3, "Thứ 4 (Tiết 1-3)", "PM01", "TS. Lê Hoàng C", "OPEN"),
                (4, "TIN301.01", 4, "2026-1", 40, 12, 5, 7, 9, "Thứ 5 (Tiết 7-9)", "A204", "PGS.TS Phạm D", "OPEN"),
                (5, "TOAN101.01", 5, "2026-1", 50, 15, 6, 1, 3, "Thứ 6 (Tiết 1-3)", "C301", "TS. Võ Thị E", "OPEN"),
            ],
        )

        conn.execute("COMMIT;")
        Exception
        if conn.in_transaction:
                conn.execute("ROLLBACK;")
        raise
            
        if owns_conn:
                conn.close()
        with self.transaction() as conn:
            conn.executescript(SCHEMA_DDL)