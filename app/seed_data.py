import json
from pathlib import Path
from typing import Dict, List

from src.services.connection import DatabaseManager
from src.services.schema import (
    AcademicRecord,
    ClassSection,
    Course,
    Enrollment,
    Prerequisite,
    Student,
)

DEFAULT_SAMPLE_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_data.json"


def load_sample_bundle(path: Path = DEFAULT_SAMPLE_PATH) -> Dict[str, List]:
    raw = json.loads(path.read_text(encoding="utf-8"))

    students = [Student(**item) for item in raw.get("students", [])]
    courses = [Course(**item) for item in raw.get("courses", [])]
    prerequisites = [Prerequisite(**item) for item in raw.get("prerequisites", [])]
    class_sections = [ClassSection(**item) for item in raw.get("class_sections", [])]
    enrollments = [Enrollment(**item) for item in raw.get("enrollments", [])]
    academic_records = [AcademicRecord(**item) for item in raw.get("academic_records", [])]

    _validate_references(
        students=students,
        courses=courses,
        class_sections=class_sections,
        enrollments=enrollments,
        academic_records=academic_records,
        prerequisites=prerequisites,
    )

    return {
        "students": students,
        "courses": courses,
        "prerequisites": prerequisites,
        "class_sections": class_sections,
        "enrollments": enrollments,
        "academic_records": academic_records,
    }


def _insert_bundle(conn, bundle: Dict[str, List]) -> None:
    for s in bundle["students"]:
        conn.execute(
            """
            INSERT OR IGNORE INTO students
                (id, student_code, full_name, email, major, academic_year, class_group)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (s.id, s.student_code, s.full_name, s.email, s.major, s.academic_year, s.class_group),
        )
        if s.class_group:
            conn.execute(
                "UPDATE students SET class_group = ? WHERE student_code = ? AND class_group = ''",
                (s.class_group, s.student_code),
            )

    for c in bundle["courses"]:
        conn.execute(
            """
            INSERT OR IGNORE INTO courses (id, course_code, course_name, credits, department)
            VALUES (?, ?, ?, ?, ?)
            """,
            (c.id, c.course_code, c.course_name, c.credits, c.department),
        )

    for p in bundle["prerequisites"]:
        conn.execute(
            """
            INSERT OR IGNORE INTO prerequisites (course_id, prerequisite_course_id)
            VALUES (?, ?)
            """,
            (p.course_id, p.prerequisite_course_id),
        )

    for sec in bundle["class_sections"]:
        conn.execute(
            """
            INSERT OR IGNORE INTO class_sections (
                id, section_code, course_id, semester, max_capacity,
                enrolled_count, day_of_week, start_period, end_period, room, lecturer
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sec.id,
                sec.section_code,
                sec.course_id,
                sec.semester,
                sec.max_capacity,
                sec.enrolled_count,
                sec.day_of_week,
                sec.start_period,
                sec.end_period,
                sec.room,
                sec.lecturer,
            ),
        )

    for enr in bundle["enrollments"]:
        conn.execute(
            """
            INSERT OR IGNORE INTO enrollments (id, student_id, section_id, registered_at, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (enr.id, enr.student_id, enr.section_id, enr.registered_at, enr.status),
        )

    for rec in bundle["academic_records"]:
        conn.execute(
            """
            INSERT OR IGNORE INTO academic_records (id, student_id, course_id, grade, is_passed)
            VALUES (?, ?, ?, ?, ?)
            """,
            (rec.id, rec.student_id, rec.course_id, rec.grade, int(rec.is_passed)),
        )


def seed_database(db: DatabaseManager, path: Path = DEFAULT_SAMPLE_PATH) -> Dict[str, int]:
    """Khởi tạo schema và nạp dữ liệu mẫu vào SQLite một cách an toàn (idempotent)."""
    bundle = load_sample_bundle(path)

    if db.db_path == ":memory:":
        conn = db.get_connection()
        try:
            from src.services.connection import SCHEMA_DDL

            conn.executescript(SCHEMA_DDL)
            _insert_bundle(conn, bundle)
            conn.commit()
        finally:
            conn.close()
    else:
        db.init_schema()
        with db.transaction() as conn:
            _insert_bundle(conn, bundle)

    return {k: len(v) for k, v in bundle.items()}


def _validate_references(
    students: List[Student],
    courses: List[Course],
    class_sections: List[ClassSection],
    enrollments: List[Enrollment],
    academic_records: List[AcademicRecord],
    prerequisites: List[Prerequisite],
) -> None:
    student_ids = {s.id for s in students if s.id is not None}
    course_ids = {c.id for c in courses if c.id is not None}
    section_ids = {sec.id for sec in class_sections if sec.id is not None}

    for prereq in prerequisites:
        if prereq.course_id not in course_ids or prereq.prerequisite_course_id not in course_ids:
            raise ValueError(f"Invalid prerequisite reference: {prereq}")

    for sec in class_sections:
        if sec.course_id not in course_ids:
            raise ValueError(f"ClassSection {sec.section_code} references unknown course_id={sec.course_id}")

    for enr in enrollments:
        if enr.student_id not in student_ids:
            raise ValueError(f"Enrollment {enr.id} references unknown student_id={enr.student_id}")
        if enr.section_id not in section_ids:
            raise ValueError(f"Enrollment {enr.id} references unknown section_id={enr.section_id}")

    for rec in academic_records:
        if rec.student_id not in student_ids:
            raise ValueError(f"AcademicRecord {rec.id} references unknown student_id={rec.student_id}")
        if rec.course_id not in course_ids:
            raise ValueError(f"AcademicRecord {rec.id} references unknown course_id={rec.course_id}")


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as tmp_dir:
        db_path = Path(tmp_dir) / "sample_seed.db"
        db = DatabaseManager(db_path)
        counts = seed_database(db)
        for k, v in counts.items():
            print(f"{k}: {v} bản ghi")
