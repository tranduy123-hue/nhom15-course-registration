import json
import sqlite3
from pathlib import Path

import pytest

from app.seed_data import DEFAULT_SAMPLE_PATH, load_sample_bundle, seed_database
from src.services.connection import DatabaseManager
from src.services.schema import (
    AcademicRecord,
    ClassSection,
    Course,
    Enrollment,
    Prerequisite,
    Student,
)


def test_load_sample_bundle_types_and_counts():
    bundle = load_sample_bundle()

    assert len(bundle["students"]) == 2
    assert len(bundle["courses"]) == 3
    assert len(bundle["prerequisites"]) == 1
    assert len(bundle["class_sections"]) == 3
    assert len(bundle["enrollments"]) == 1
    assert len(bundle["academic_records"]) == 1

    assert all(isinstance(x, Student) for x in bundle["students"])
    assert all(isinstance(x, Course) for x in bundle["courses"])
    assert all(isinstance(x, Prerequisite) for x in bundle["prerequisites"])
    assert all(isinstance(x, ClassSection) for x in bundle["class_sections"])
    assert all(isinstance(x, Enrollment) for x in bundle["enrollments"])
    assert all(isinstance(x, AcademicRecord) for x in bundle["academic_records"])


def test_seed_database_populates_and_is_idempotent(tmp_path: Path):
    db_file = tmp_path / "seed_test.db"
    db = DatabaseManager(db_file)

    first_counts = seed_database(db)
    second_counts = seed_database(db)

    assert first_counts == second_counts

    conn = db.get_connection()
    try:
        fk_enabled = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk_enabled == 1

        assert conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0] == 3
        assert conn.execute("SELECT COUNT(*) FROM prerequisites").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM class_sections").fetchone()[0] == 3
        assert conn.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM academic_records").fetchone()[0] == 1
    finally:
        conn.close()


def test_load_sample_bundle_rejects_invalid_foreign_key(tmp_path: Path):
    raw = json.loads(DEFAULT_SAMPLE_PATH.read_text(encoding="utf-8"))
    raw["class_sections"][0]["course_id"] = 99999

    bad_file = tmp_path / "bad_sample.json"
    bad_file.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(ValueError, match="unknown course_id"):
        load_sample_bundle(bad_file)


def test_seed_database_enforces_foreign_keys_on_direct_insert(tmp_path: Path):
    db = DatabaseManager(tmp_path / "fk_check.db")
    seed_database(db)

    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO enrollments (student_id, section_id, registered_at, status)
                VALUES (9999, 1, '2026-12-02T20:00:00', 'REGISTERED')
                """
            )
