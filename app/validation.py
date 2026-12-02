"""US4: Tự động kiểm tra điều kiện tiên quyết, trùng lịch học và giới hạn tín chỉ."""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import ClassSection, Student
from .repository import Repository

PREREQUISITE_NOT_MET = "PREREQUISITE_NOT_MET"
SCHEDULE_CONFLICT = "SCHEDULE_CONFLICT"
ALREADY_REGISTERED = "ALREADY_REGISTERED"
CREDIT_LIMIT_EXCEEDED = "CREDIT_LIMIT_EXCEEDED"

MAX_CREDITS_PER_SEMESTER = 24


@dataclass(frozen=True)
class Violation:
    code: str
    message: str
    related: tuple[str, ...] = ()  # mã môn tiên quyết còn thiếu / id lớp bị trùng


@dataclass(frozen=True)
class ValidationResult:
    violations: tuple[Violation, ...] = field(default_factory=tuple)

    @property
    def ok(self) -> bool:
        return not self.violations


def classes_overlap(a: ClassSection, b: ClassSection) -> bool:
    """Hai lớp trùng lịch khi cùng thứ, giao nhau về tiết/giờ học và về tuần học.

    Nếu cả hai lớp có số tiết (dữ liệu SQLite) thì so theo tiết (bao gồm đầu cuối);
    ngược lại so theo giờ bắt đầu/kết thúc.
    """
    if a.weekday != b.weekday:
        return False
    if a.week_start > b.week_end or b.week_start > a.week_end:
        return False
    if None not in (a.start_period, a.end_period, b.start_period, b.end_period):
        return a.start_period <= b.end_period and b.start_period <= a.end_period
    return a.start < b.end and b.start < a.end


def _describe_slot(section: ClassSection) -> str:
    if section.start_period is not None and section.end_period is not None:
        return f"Thứ {section.weekday}, tiết {section.start_period}-{section.end_period}"
    return f"Thứ {section.weekday}, {section.start:%H:%M}-{section.end:%H:%M}"


def check_prerequisites(
    student: Student, section: ClassSection, repo: Repository
) -> list[Violation]:
    course = repo.get_course(section.course_code)
    missing = tuple(c for c in course.prerequisites if c not in student.completed_courses)
    if not missing:
        return []
    return [
        Violation(
            PREREQUISITE_NOT_MET,
            f"Chưa hoàn thành môn tiên quyết: {', '.join(missing)}",
            missing,
        )
    ]


def check_schedule_conflicts(
    section: ClassSection, registered: list[ClassSection]
) -> list[Violation]:
    violations: list[Violation] = []
    for other in registered:
        if other.id == section.id:
            continue
        if other.semester != section.semester:
            continue  # khác học kỳ thì không thể trùng lịch
        if classes_overlap(section, other):
            violations.append(
                Violation(
                    SCHEDULE_CONFLICT,
                    f"Trùng lịch với lớp {other.id} ({_describe_slot(other)})",
                    (other.id,),
                )
            )
    return violations


def check_credit_limit(
    section: ClassSection, registered: list[ClassSection], repo: Repository
) -> list[Violation]:
    """Tổng tín chỉ trong học kỳ (đã đăng ký + lớp mới) không được vượt 24."""
    current = sum(
        repo.get_course(other.course_code).credits
        for other in registered
        if other.semester == section.semester and other.id != section.id
    )
    new_credits = repo.get_course(section.course_code).credits
    if current + new_credits <= MAX_CREDITS_PER_SEMESTER:
        return []
    return [
        Violation(
            CREDIT_LIMIT_EXCEEDED,
            f"Vượt giới hạn {MAX_CREDITS_PER_SEMESTER} tín chỉ/học kỳ "
            f"(đã đăng ký {current}, môn này {new_credits})",
        )
    ]


def validate_enrollment(repo: Repository, student_id: str, class_id: str) -> ValidationResult:
    """Kiểm tra sinh viên có được đăng ký lớp hay không.

    Ném NotFoundError nếu sinh viên / lớp / môn học không tồn tại.
    """
    student = repo.get_student(student_id)
    section = repo.get_class(class_id)
    registered = repo.registered_classes_of(student_id)

    if any(r.id == section.id for r in registered):
        return ValidationResult(
            (Violation(ALREADY_REGISTERED, f"Đã đăng ký lớp {section.id} trước đó", (section.id,)),)
        )

    violations = check_prerequisites(student, section, repo)
    violations += check_schedule_conflicts(section, registered)
    violations += check_credit_limit(section, registered, repo)
    return ValidationResult(tuple(violations))
