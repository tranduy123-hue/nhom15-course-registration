"""
Atomic Course Registration Engine with Concurrency & Capacity Protection.
Task: DKMH-7 (US3)
Author: Trần Duy (tranduy123-hue)
"""
import sqlite3
from dataclasses import dataclass
from typing import Optional, Callable, Dict, Any
from app.repository import SQLiteRepository
from app.validation import ValidationResult, validate_enrollment
from src.services.connection import SCHEMA_DDL, ensure_schema_upgrades
from src.services.course_service import assert_registration_open


class RegistrationError(Exception):
    """Base exception for course registration failures."""
    pass


class EnrollmentValidationError(RegistrationError):
    def __init__(self, validation: ValidationResult):
        self.validation = validation
        super().__init__(validation.violations[0].message)


class CapacityExceededError(RegistrationError):
    """Raised when the class section has reached maximum capacity."""
    pass


class DuplicateCourseError(RegistrationError):
    """Raised when student tries to register more than one section of the same course in a semester."""
    pass


class SectionNotFoundError(RegistrationError):
    """Raised when the requested class section does not exist."""
    pass


class StudentNotFoundError(RegistrationError):
    """Raised when the student does not exist."""
    pass


class PrerequisiteNotMetError(RegistrationError):
    """Raised when student has not completed required prerequisites."""
    pass


class ScheduleConflictError(RegistrationError):
    """Raised when the section time conflicts with existing enrolled courses."""
    pass


@dataclass
class RegistrationResult:
    """Outcome payload of a course registration request."""
    success: bool
    enrollment_id: int
    student_id: int
    section_id: int
    course_name: str
    message: str


class RegistrationService:
    """
    Core transactional engine managing atomic class section enrollments.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.init_schema()

    def init_schema(self) -> None:
        """Create necessary relational tables if not present."""
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA_DDL)
        ensure_schema_upgrades(self.conn)

    def register_course(
        self,
        student_id: int,
        section_id: int,
        prerequisite_validator: Optional[Callable[[sqlite3.Connection, int, int], bool]] = None,
        conflict_detector: Optional[Callable[[sqlite3.Connection, int, Dict[str, Any]], bool]] = None
    ) -> RegistrationResult:
        """
        Execute an atomic enrollment transaction for a student into a class section.
        Protects against race conditions, capacity overflows, and duplicate course enrollments.
        """
        cursor = self.conn.cursor()

        try:
            if not self.conn.in_transaction:
                self.conn.execute("BEGIN IMMEDIATE;")
            assert_registration_open(self.conn)
            # 1. Verify student existence
            cursor.execute("SELECT id, student_code FROM students WHERE id = ?", (student_id,))
            student_row = cursor.fetchone()
            if not student_row:
                raise StudentNotFoundError(f"Student ID {student_id} not found")

            # 2. Query target section with lock/atomicity in current transaction
            cursor.execute(
                """
                SELECT cs.id, cs.section_code, cs.course_id, c.course_name, cs.semester,
                       cs.max_capacity, cs.enrolled_count, cs.day_of_week, cs.start_period, cs.end_period, cs.status
                FROM class_sections cs
                JOIN courses c ON cs.course_id = c.id
                WHERE cs.id = ?
                """,
                (section_id,)
            )
            section = cursor.fetchone()
            if not section:
                raise SectionNotFoundError(f"Class section ID {section_id} not found")

            (
                sec_id, sec_code, course_id, course_name, semester,
                max_capacity, enrolled_count, day_of_week, start_p, end_p, status
            ) = section

            # 3. Check section capacity
            if status in ("CLOSED", "CANCELLED"):
                raise PermissionError("Lớp học phần đã đóng hoặc bị hủy")
            validation = validate_enrollment(SQLiteRepository(self.conn), student_row[1], sec_code)
            if not validation.ok:
                raise EnrollmentValidationError(validation)
            if status == "FULL" or enrolled_count >= max_capacity:
                raise CapacityExceededError(
                    f"Class section '{sec_code}' is full (Capacity: {enrolled_count}/{max_capacity})"
                )

            # 4. Check duplicate course in the same semester
            cursor.execute(
                """
                SELECT cs.section_code
                FROM enrollments e
                JOIN class_sections cs ON e.section_id = cs.id
                WHERE e.student_id = ?
                  AND cs.course_id = ?
                  AND cs.semester = ?
                  AND UPPER(e.status) IN ('ENROLLED', 'REGISTERED')
                """,
                (student_id, course_id, semester)
            )
            existing_enrollment = cursor.fetchone()
            if existing_enrollment:
                raise DuplicateCourseError(
                    f"Student has already enrolled in another section ({existing_enrollment[0]}) of course '{course_name}'"
                )

            # 5. External validation hook: Prerequisites
            if prerequisite_validator:
                is_valid = prerequisite_validator(self.conn, student_id, course_id)
                if not is_valid:
                    raise PrerequisiteNotMetError(
                        f"Prerequisites not met for course '{course_name}'"
                    )

            # 6. External validation hook: Schedule conflicts
            if conflict_detector:
                section_info = {
                    "id": sec_id,
                    "day_of_week": day_of_week,
                    "start_period": start_p,
                    "end_period": end_p,
                    "semester": semester
                }
                has_conflict = conflict_detector(self.conn, student_id, section_info)
                if has_conflict:
                    raise ScheduleConflictError(
                        f"Schedule conflict detected for section '{sec_code}' (Day {day_of_week}, Periods {start_p}-{end_p})"
                    )

            # 7. Atomic capacity increment with guard condition
            cursor.execute(
                """
                UPDATE class_sections
                SET enrolled_count = enrolled_count + 1,
                    status = CASE WHEN enrolled_count + 1 = max_capacity THEN 'FULL' ELSE 'OPEN' END
                WHERE id = ? AND enrolled_count < max_capacity
                """,
                (section_id,)
            )
            if cursor.rowcount != 1:
                raise CapacityExceededError(
                    f"Class section '{sec_code}' was filled concurrently by another student"
                )

            # 8. Record active enrollment
            cursor.execute(
                """
                INSERT INTO enrollments (student_id, section_id, status)
                VALUES (?, ?, 'ENROLLED')
                ON CONFLICT(student_id, section_id) DO UPDATE SET
                    status = 'ENROLLED',
                    registered_at = CURRENT_TIMESTAMP
                """,
                (student_id, section_id)
            )
            enrollment_id = cursor.execute(
                "SELECT id FROM enrollments WHERE student_id = ? AND section_id = ?",
                (student_id, section_id),
            ).fetchone()[0]
            self.conn.commit()

            return RegistrationResult(
                success=True,
                enrollment_id=enrollment_id,
                student_id=student_id,
                section_id=section_id,
                course_name=course_name,
                message=f"Successfully registered section '{sec_code}' for course '{course_name}'"
            )

        except Exception:
            self.conn.rollback()
            raise
