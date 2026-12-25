"""API FastAPI hợp nhất cho Hệ thống Quản lý & Đăng ký Môn học (US1–US8 + Web UI)."""

from __future__ import annotations

import os
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.api.admin_routes import router as admin_router
from src.api.dependencies import get_current_user, get_db, require_report_access, require_student_access
from src.services.auth_service import (
    AccountLockedError,
    AuthService,
    InvalidCredentialsError,
    UserAlreadyExistsError,
    UserNotFoundError,
    issue_token,
)
from src.services.connection import DatabaseManager, seed_sample_data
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
    EnrollmentValidationError,
    RegistrationService,
    SectionNotFoundError,
    StudentNotFoundError,
)
from src.services.schedule_tuition_service import (
    ScheduleTuitionService,
    StudentNotFoundForScheduleError,
)

from .reporting import build_report, export_csv, export_xlsx
from .repository import NotFoundError, SQLiteRepository
from .web_report import router as web_report_router
from .web_ui import router as web_ui_router
from .validation import ALREADY_REGISTERED, ValidationResult, validate_enrollment

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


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
app.include_router(web_ui_router)
app.include_router(web_report_router)
app.include_router(admin_router)


def _open_sqlite_connection(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_repo(conn: sqlite3.Connection = Depends(get_db)) -> SQLiteRepository:
    """Repository SQLite cho US4/US8, dùng chung kết nối với các service khác."""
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
    """Only an administrator can link a student record or grant a privileged role."""
    auth_service = AuthService(conn)
    if req.role != "STUDENT" or req.student_code is not None:
        if not authorization or get_current_user(authorization, conn)["role"] != "ADMIN":
            raise HTTPException(status_code=403, detail="Chỉ quản trị viên được gán vai trò hoặc mã sinh viên")
    if req.student_code is not None:
        student = conn.execute("SELECT id FROM students WHERE student_code = ?", (req.student_code,)).fetchone()
        if not student or req.role != "STUDENT":
            raise HTTPException(status_code=422, detail="Liên kết sinh viên không hợp lệ")
        if conn.execute("SELECT 1 FROM users WHERE student_code = ?", (req.student_code,)).fetchone():
            raise HTTPException(status_code=409, detail="Mã sinh viên đã có tài khoản")

    try:
        return auth_service.register_user(
            username=req.username,
            password=req.password,
            role=req.role,
            full_name=req.full_name,
            student_code=req.student_code,
            student_id=student[0] if req.student_code is not None else None,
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
def _register(conn: sqlite3.Connection, student_id: int, section_id: int, *, by_code: bool):
    try:
        return RegistrationService(conn).register_course(student_id, section_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (StudentNotFoundError, SectionNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (CapacityExceededError, DuplicateCourseError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EnrollmentValidationError as exc:
        # The numeric API uses 409 for duplicates, the code-based API reports violations.
        if not by_code and exc.validation.violations[0].code == ALREADY_REGISTERED:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Yêu cầu đăng ký vi phạm điều kiện học vụ",
                "violations": _violations_payload(exc.validation),
            },
        ) from exc


@app.post("/api/registrations", status_code=201)
def register_section(
    req: RegistrationRequest,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    require_student_access(current_user, student_id=req.student_id)
    result = _register(conn, req.student_id, req.section_id, by_code=False)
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
def validate(
    req: EnrollmentRequest,
    current_user: dict = Depends(get_current_user),
    repo: SQLiteRepository = Depends(get_repo),
) -> dict:
    """Chỉ kiểm tra, không ghi dữ liệu."""
    require_student_access(current_user, student_code=req.student_id)
    result = _validate_or_404(repo, req)
    return {"ok": result.ok, "violations": _violations_payload(result)}


@app.post("/api/enrollments", status_code=201)
def enroll(
    req: EnrollmentRequest,
    current_user: dict = Depends(get_current_user),
    repo: SQLiteRepository = Depends(get_repo),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    require_student_access(current_user, student_code=req.student_id)
    try:
        student_pk, section_pk = repo.internal_ids(req.student_id, req.class_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    registration = _register(conn, student_pk, section_pk, by_code=True)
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
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Hủy đăng ký học phần của sinh viên và giảm sĩ số lớp atomically."""
    require_student_access(current_user, student_id=student_id)
    service = EnrollmentCancellationService(conn)
    try:
        result = service.cancel_enrollment(student_id=student_id, section_id=section_id)
    except (
        StudentNotFoundForCancelError,
        SectionNotFoundForCancelError,
        EnrollmentNotFoundError,
    ) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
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
def list_students(
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    require_student_access(current_user)
    query = "SELECT id, student_code, full_name, email, major, academic_year, class_group FROM students"
    if current_user["role"] == "STUDENT":
        rows = conn.execute(query + " WHERE id = ?", (current_user["student_id"],))
    else:
        rows = conn.execute(query + " ORDER BY id")
    return [dict(r) for r in rows]


@app.get("/api/students/{student_id}/schedule-tuition")
def get_schedule_tuition(
    student_id: int,
    current_user: dict = Depends(get_current_user),
    semester: Optional[str] = Query(None),
    tuition_per_credit: Optional[int] = Query(None, ge=0),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Trả về thời khóa biểu cá nhân và học phí tạm tính của sinh viên."""
    require_student_access(current_user, student_id=student_id)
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
@app.get("/api/classes/{class_id}/enrollments/report", dependencies=[Depends(require_report_access)])
def class_report(class_id: str, repo: SQLiteRepository = Depends(get_repo)) -> JSONResponse:
    """US8 / AC8.1: STT, Mã SV, Họ tên, Lớp sinh hoạt, Email, Ngày giờ đăng ký.

    Chỉ ADMIN/ACADEMIC_AFFAIR (``require_report_access``); thiếu/sai token → 401, STUDENT → 403.
    """
    try:
        report = build_report(repo, class_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    payload = {
        "class_id": report.class_id,
        "course_code": report.course_code,
        "course_name": report.course_name,
        "lecturer": report.lecturer,
        "semester": report.semester,
        "capacity": report.capacity,
        "total": report.total,
        "fill_rate": round(report.fill_rate, 4),
        "students": [
            {
                "index": r.index,
                "student_id": r.student_id,
                "full_name": r.full_name,
                "class_group": r.class_group,
                "email": r.email,
                "registered_at": r.registered_at.isoformat(),
            }
            for r in report.rows
        ],
    }
    # Dữ liệu sinh viên: không cho trình duyệt/proxy lưu cache.
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


@app.get("/api/classes/{class_id}/enrollments/export", dependencies=[Depends(require_report_access)])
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
        headers={
            "Content-Disposition": f'attachment; filename="lop_{safe_name}.{format}"',
            "Cache-Control": "no-store",
        },
    )


class NoCacheStaticFiles(StaticFiles):
    """Luôn kiểm tra lại với server để không chạy CSS/JS cũ sau khi cập nhật."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


for _folder in ("css", "js"):
    if (WEB_DIR / _folder).is_dir():
        app.mount(f"/{_folder}", NoCacheStaticFiles(directory=str(WEB_DIR / _folder)), name=f"web-{_folder}")
