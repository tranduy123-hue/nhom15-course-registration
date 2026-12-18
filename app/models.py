"""Mô hình miền (domain) của hệ thống đăng ký môn học."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from enum import Enum


class EnrollmentStatus(str, Enum):
    REGISTERED = "registered"  # đăng ký chính thức
    CANCELLED = "cancelled"  # đã hủy


@dataclass(frozen=True)
class Student:
    id: str  # MSSV
    full_name: str
    completed_courses: frozenset[str] = frozenset()  # mã môn đã hoàn thành (đạt)
    email: str = ""  # email sinh viên (US8, AC8.1)
    class_group: str = ""  # lớp sinh hoạt (US8, AC8.1)


@dataclass(frozen=True)
class Course:
    code: str
    name: str
    credits: int
    prerequisites: tuple[str, ...] = ()  # mã các môn tiên quyết


@dataclass(frozen=True)
class ClassSection:
    """Lớp học phần: một môn học mở vào một khung giờ cụ thể."""

    id: str
    course_code: str
    weekday: int  # 2..8 (2 = Thứ Hai, ..., 8 = Chủ Nhật)
    start: time
    end: time
    room: str = ""
    capacity: int = 0
    lecturer: str = ""
    week_start: int = 1  # tuần bắt đầu học
    week_end: int = 15  # tuần kết thúc
    semester: str = ""  # học kỳ; rỗng = không phân biệt học kỳ
    start_period: int | None = None  # tiết bắt đầu (nếu có thì dùng để so trùng lịch)
    end_period: int | None = None  # tiết kết thúc (bao gồm)

    def __post_init__(self) -> None:
        if not 2 <= self.weekday <= 8:
            raise ValueError("weekday phải nằm trong khoảng 2..8")
        if self.start >= self.end:
            raise ValueError("Giờ bắt đầu phải trước giờ kết thúc")
        if self.week_start > self.week_end:
            raise ValueError("week_start phải <= week_end")


@dataclass(frozen=True)
class RosterEntry:
    """Một sinh viên có đăng ký còn hiệu lực trong lớp (một dòng của báo cáo US8)."""

    student_id: str
    full_name: str
    class_group: str
    email: str
    registered_at: datetime


@dataclass(frozen=True)
class ClassRoster:
    """Ảnh chụp nhất quán của một lớp học phần: thông tin lớp, sức chứa và danh sách đăng ký.

    Toàn bộ dữ liệu được đọc trong cùng một thời điểm nên ``len(entries)`` luôn khớp với
    ``capacity`` ở cùng thời điểm đó, kể cả khi có người đăng ký hoặc hủy đồng thời.
    """

    class_id: str
    course_code: str
    course_name: str
    lecturer: str
    capacity: int
    semester: str
    entries: tuple[RosterEntry, ...] = ()


@dataclass
class Enrollment:
    student_id: str
    class_id: str
    status: EnrollmentStatus = EnrollmentStatus.REGISTERED
    registered_at: datetime = field(default_factory=datetime.now)
