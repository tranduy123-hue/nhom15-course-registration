"""API FastAPI hợp nhất cho Hệ thống Quản lý & Đăng ký Môn học (US1–US4, US8 + Web UI)."""

from __future__ import annotations

import os
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Generator, Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.services.auth_service import (
    AccountLockedError,
    AuthService,
    InvalidCredentialsError,
    InvalidTokenError,
    UserAlreadyExistsError,
    UserNotFoundError,
    issue_token,
    verify_token,
)
from src.services.connection import SCHEMA_DDL, DatabaseManager, seed_sample_data
from src.services.courses import router as courses_router
from src.services.enrollment_service import (
    CancellationDeadlineError,
    EnrollmentCancellationService,
    EnrollmentNotFoundError,
    SectionNotFoundForCancelError,
    StudentNotFoundForCancelError,
)
from src.services.registration_service import (
    CapacityExceededError,
    DuplicateCourseError,
    PrerequisiteNotMetError,
    RegistrationService,
    ScheduleConflictError,
    SectionNotFoundError,
    StudentNotFoundError,
)
from src.services.schedule_tuition_service import (
    ScheduleTuitionService,
    StudentNotFoundForScheduleError,
)

from .reporting import build_report, export_csv, export_xlsx
from .repository import NotFoundError, SQLiteRepository
from .validation import ValidationResult, validate_enrollment

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
_VALIDATION_422_CODES = {"PREREQUISITE_NOT_MET", "SCHEDULE_CONFLICT", "CREDIT_LIMIT_EXCEEDED"}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.environ.get("CRMS_AUTO_SEED") == "1":
        db_path = os.environ.get("CRMS_DB_PATH", "course_registration.db")
        manager = DatabaseManager(db_path)
        manager.init_schema()
        seed_sample_data(manager)
    yield


app = FastAPI(title="Đăng ký môn học", version="0.2.0", lifespan=lifespan)
app.include_router(courses_router)


def _open_sqlite_connection(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Dependency cung cấp kết nối SQLite thống nhất qua DatabaseManager cho từng request."""
    db_path = os.environ.get("CRMS_DB_PATH", "course_registration.db")
    db_manager = DatabaseManager(db_path)
    conn = _open_sqlite_connection(db_manager.db_path)
    try:
        conn.executescript(SCHEMA_DDL)
        AuthService(conn)
        RegistrationService(conn)
        yield conn
    finally:
        conn.close()


def get_repo(conn: sqlite3.Connection = Depends(get_db)) -> SQLiteRepository:
    """Repository SQLite cho US4/US8, dùng chung kết nối với các service khác."""
    conn.executescript(SCHEMA_DDL)
    return SQLiteRepository(conn)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)
    full_name: str = Field(..., min_length=1)
    student_code: Optional[str] = None
    role: str = "STUDENT"


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class RegistrationRequest(BaseModel):
    student_id: int
    section_id: int


class EnrollmentRequest(BaseModel):
    student_id: str
    class_id: str


def _extract_bearer_token(authorization: Optional[str]) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Thiếu hoặc sai định dạng Bearer token")
    return authorization.split(" ", 1)[1].strip()


def get_current_user(
    authorization: Optional[str] = Header(None),
    conn: sqlite3.Connection = Depends(get_db),
) -> Dict[str, Any]:
    token = _extract_bearer_token(authorization)
    try:
        claims = verify_token(token)
    except InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    user = AuthService(conn).get_user_by_id(int(claims["sub"]))
    if not user:
        raise HTTPException(status_code=401, detail="Tài khoản không còn tồn tại")
    return user


@app.get("/health")
def health_check() -> Dict[str, str]:
    return {"status": "ok"}


# ---------- US1 (Auth & RBAC) ----------
@app.post("/api/auth/register", status_code=201)
def register_account(
    req: RegisterRequest,
    authorization: Optional[str] = Header(None),
    conn: sqlite3.Connection = Depends(get_db),
) -> Dict[str, Any]:
    """Đăng ký tài khoản mới; tạo vai trò quản trị yêu cầu Bearer token ADMIN."""
    auth_service = AuthService(conn)
    if req.role != "STUDENT":
        if not authorization:
            raise HTTPException(
                status_code=403,
                detail="Chỉ quản trị viên mới có quyền tạo tài khoản ngoài vai trò STUDENT",
            )
        caller = get_current_user(authorization=authorization, conn=conn)
        if caller["role"] != "ADMIN":
            raise HTTPException(
                status_code=403,
                detail="Chỉ quản trị viên mới có quyền tạo tài khoản ngoài vai trò STUDENT",
            )

    try:
        return auth_service.register_user(
            username=req.username,
            password=req.password,
            role=req.role,
            full_name=req.full_name,
            student_code=req.student_code,
        )
    except UserAlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/auth/login")
def login(req: LoginRequest, conn: sqlite3.Connection = Depends(get_db)) -> Dict[str, Any]:
    """Đăng nhập và nhận Bearer token phiên làm việc."""
    auth_service = AuthService(conn)
    try:
        user = auth_service.authenticate(req.username, req.password)
    except AccountLockedError as exc:
        raise HTTPException(status_code=423, detail=str(exc)) from exc
    except (UserNotFoundError, InvalidCredentialsError) as exc:
        raise HTTPException(status_code=401, detail="Tên đăng nhập hoặc mật khẩu không đúng") from exc

    return {
        "access_token": issue_token(user),
        "token_type": "bearer",
        "user": user,
    }


@app.get("/api/auth/me")
def read_current_user(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """Trả về thông tin tài khoản đang đăng nhập từ Bearer token."""
    return current_user


# ---------- US3 + US4 (Atomic Course Registration with Validation via SQLite) ----------
@app.post("/api/registrations", status_code=201)
def register_section(
    req: RegistrationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> Dict[str, Any]:
    """Đăng ký lớp học phần an toàn giao dịch SQLite (kèm kiểm tra tiên quyết, trùng lịch, tín chỉ)."""
    student_row = conn.execute(
        "SELECT id, student_code FROM students WHERE id = ?",
        (req.student_id,),
    ).fetchone()

    if current_user["role"] == "STUDENT":
        if student_row and student_row[1] != current_user.get("student_code"):
            raise HTTPException(
                status_code=403,
                detail="Sinh viên không được phép đăng ký học phần thay cho sinh viên khác",
            )
        if not student_row and not current_user.get("student_code"):
            raise HTTPException(status_code=403, detail="Tài khoản chưa liên kết mã sinh viên")

    section_row = conn.execute(
        "SELECT section_code FROM class_sections WHERE id = ?",
        (req.section_id,),
    ).fetchone()

    if student_row and section_row:
        repo = SQLiteRepository(conn)
        validation = validate_enrollment(repo, student_row[1], section_row[0])
        academic_violations = [
            v for v in validation.violations if v.code in _VALIDATION_422_CODES
        ]
        if academic_violations:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Yêu cầu đăng ký vi phạm điều kiện học vụ",
                    "violations": [
                        {"code": v.code, "message": v.message, "related": list(v.related)}
                        for v in academic_violations
                    ],
                },
            )

    reg_service = RegistrationService(conn)
    try:
        result = reg_service.register_course(req.student_id, req.section_id)
    except (StudentNotFoundError, SectionNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (CapacityExceededError, DuplicateCourseError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (PrerequisiteNotMetError, ScheduleConflictError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {
        "success": result.success,
        "enrollment_id": result.enrollment_id,
        "student_id": result.student_id,
        "section_id": result.section_id,
        "course_name": result.course_name,
        "message": result.message,
    }


def _violations_payload(result: ValidationResult) -> list[dict]:
    return [
        {"code": v.code, "message": v.message, "related": list(v.related)}
        for v in result.violations
    ]


def _validate_or_404(repo: SQLiteRepository, req: EnrollmentRequest) -> ValidationResult:
    try:
        return validate_enrollment(repo, req.student_id, req.class_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---------- US4 ----------
@app.post("/api/enrollments/validate")
def validate(req: EnrollmentRequest, repo: SQLiteRepository = Depends(get_repo)) -> dict:
    """Chỉ kiểm tra, không ghi dữ liệu."""
    result = _validate_or_404(repo, req)
    return {"ok": result.ok, "violations": _violations_payload(result)}


@app.post("/api/enrollments", status_code=201)
def enroll(
    req: EnrollmentRequest,
    repo: SQLiteRepository = Depends(get_repo),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Đăng ký lớp; hệ thống tự từ chối nếu thiếu tiên quyết, trùng lịch hoặc quá 24 tín chỉ."""
    result = _validate_or_404(repo, req)
    if not result.ok:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Yêu cầu đăng ký bị từ chối",
                "violations": _violations_payload(result),
            },
        )
    student_pk, section_pk = repo.internal_ids(req.student_id, req.class_id)
    try:
        registration = RegistrationService(conn).register_course(student_pk, section_pk)
    except (CapacityExceededError, DuplicateCourseError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (StudentNotFoundError, SectionNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "student_id": req.student_id,
        "class_id": req.class_id,
        "status": "registered",
        "enrollment_id": registration.enrollment_id,
    }


# ---------- US5: Hủy môn học ----------
@app.delete("/api/enrollments/{section_id}")
def cancel_enrollment(
    section_id: int,
    student_id: int = Query(..., gt=0),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Hủy đăng ký học phần của sinh viên và giảm sĩ số lớp atomically."""
    service = EnrollmentCancellationService(conn)
    try:
        result = service.cancel_enrollment(student_id=student_id, section_id=section_id)
    except (
        StudentNotFoundForCancelError,
        SectionNotFoundForCancelError,
        EnrollmentNotFoundError,
    ) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CancellationDeadlineError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {
        "success": result.success,
        "enrollment_id": result.enrollment_id,
        "student_id": result.student_id,
        "section_id": result.section_id,
        "course_code": result.course_code,
        "course_name": result.course_name,
        "section_code": result.section_code,
        "semester": result.semester,
        "status": result.status,
        "enrolled_count": result.enrolled_count,
        "message": result.message,
    }


# ---------- US6: Thời khóa biểu & Học phí ----------
@app.get("/api/students")
def list_students(conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    """Trả về danh sách sinh viên hiện có trong CSDL cho Web UI."""
    rows = conn.execute(
        "SELECT id, student_code, full_name, email, major, academic_year FROM students ORDER BY id"
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/students/{student_id}/schedule-tuition")
def get_schedule_tuition(
    student_id: int,
    semester: Optional[str] = Query(None),
    tuition_per_credit: Optional[int] = Query(None, ge=0),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Trả về thời khóa biểu cá nhân và học phí tạm tính của sinh viên."""
    service = ScheduleTuitionService(conn)
    try:
        summary = service.get_personal_schedule_and_tuition(
            student_id=student_id,
            semester=semester,
            tuition_per_credit=tuition_per_credit,
        )
    except StudentNotFoundForScheduleError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "student_id": summary.student_id,
        "semester": summary.semester,
        "tuition_per_credit": summary.tuition_per_credit,
        "total_courses": summary.total_courses,
        "total_credits": summary.total_credits,
        "estimated_tuition": summary.estimated_tuition,
        "items": [
            {
                "enrollment_id": item.enrollment_id,
                "section_id": item.section_id,
                "section_code": item.section_code,
                "course_id": item.course_id,
                "course_code": item.course_code,
                "course_name": item.course_name,
                "credits": item.credits,
                "semester": item.semester,
                "day_of_week": item.day_of_week,
                "day_label": item.day_label,
                "start_period": item.start_period,
                "end_period": item.end_period,
                "room": item.room,
                "lecturer": item.lecturer,
                "tuition_amount": item.tuition_amount,
            }
            for item in summary.items
        ],
    }


# ---------- US8 ----------
@app.get("/api/classes/{class_id}/enrollments/report")
def class_report(class_id: str, repo: SQLiteRepository = Depends(get_repo)) -> dict:
    try:
        report = build_report(repo, class_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "class_id": report.class_id,
        "course_code": report.course_code,
        "course_name": report.course_name,
        "lecturer": report.lecturer,
        "capacity": report.capacity,
        "total": report.total,
        "fill_rate": round(report.fill_rate, 4),
        "students": [
            {
                "index": r.index,
                "student_id": r.student_id,
                "full_name": r.full_name,
                "registered_at": r.registered_at.isoformat(),
            }
            for r in report.rows
        ],
    }


@app.get("/api/classes/{class_id}/enrollments/export")
def class_export(
    class_id: str,
    format: Literal["csv", "xlsx"] = Query("csv"),
    repo: SQLiteRepository = Depends(get_repo),
) -> Response:
    try:
        report = build_report(repo, class_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    safe_name = re.sub(r"[^A-Za-z0-9_-]", "_", class_id)
    if format == "csv":
        content, media = export_csv(report), "text/csv; charset=utf-8"
    else:
        content = export_xlsx(report)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="lop_{safe_name}.{format}"'},
    )


if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
