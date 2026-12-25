"""Xóa dữ liệu môn/lớp cũ và nạp mới học phần chuyên môn ngành Sư phạm Tin học từ data/courses_sptin.csv."""

import csv
import sqlite3
from pathlib import Path

DB = "course_registration.db"
CSV_FILE = Path("data/courses_sptin.csv")
GROUP_PREFIX = "Chuyên môn ngành"
SEMESTER = "2026-1"

YEAR_TO_STUDY_YEAR = {
    "2025-2026": 1,  # Năm 1 (26SX)
    "2026-2027": 2,  # Năm 2 (25SX)
    "2027-2028": 3,  # Năm 3 (24SX)
    "2028-2029": 4,  # Năm 4 (23SX)
}

conn = sqlite3.connect(DB)
conn.execute("PRAGMA foreign_keys = ON")

# 1. Xóa dữ liệu đăng ký, lớp học phần và môn học cũ (giữ nguyên bảng sinh viên/users)
tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
for tbl in ("registrations", "enrollments", "prerequisites", "class_sections", "courses"):
    if tbl in tables:
        conn.execute(f"DELETE FROM {tbl}")

# Đảm bảo bảng courses có đủ các cột cần thiết
cols = [r[1] for r in conn.execute("PRAGMA table_info(courses)")]
for col_name, col_def in (
    ("department", "TEXT NOT NULL DEFAULT ''"),
    ("study_year", "INTEGER NOT NULL DEFAULT 1"),
    ("study_semester", "INTEGER NOT NULL DEFAULT 1"),
):
    if col_name not in cols:
        conn.execute(f"ALTER TABLE courses ADD COLUMN {col_name} {col_def}")

# 2. Nạp môn học mới và tự tạo 1 lớp học phần OPEN cho mỗi môn trong học kỳ 2026-1
slots = [(1, 3), (4, 6), (7, 9), (10, 12)]
added_courses = added_sections = 0

with CSV_FILE.open(encoding="utf-8-sig", newline="") as f:
    for idx, row in enumerate(csv.DictReader(f)):
        if not row["knowledge_group"].strip().startswith(GROUP_PREFIX):
            continue

        code = row["course_code"].strip()
        study_year = YEAR_TO_STUDY_YEAR.get(row["academic_year"].strip(), 1)
        study_sem = int(row["semester"])

        cur = conn.execute(
            """
            INSERT INTO courses (course_code, course_name, credits, department, study_year, study_semester)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (code, row["course_name"].strip(), int(row["credits"]), row["department"].strip(), study_year, study_sem),
        )
        course_id = cur.lastrowid
        added_courses += 1

        day = 2 + (idx % 6)  # Thứ 2 -> Thứ 7
        start_p, end_p = slots[(idx // 6) % len(slots)]
        schedule = f"Thứ {day}, Tiết {start_p}-{end_p}"
        room = f"P.{201 + (idx % 10)}"

        conn.execute(
            """
            INSERT INTO class_sections (
                section_code, course_id, semester, max_capacity, enrolled_count,
                day_of_week, start_period, end_period, schedule, room, lecturer, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"{code}-01",
                course_id,
                SEMESTER,
                50,
                0,
                day,
                start_p,
                end_p,
                schedule,
                room,
                "Giảng viên SPTin",
                "OPEN",
            ),
        )
        added_sections += 1

conn.commit()
conn.close()
print(f"Xong! Đã nạp {added_courses} học phần và mở {added_sections} lớp học phần cho kỳ {SEMESTER}.")