from __future__ import annotations

import html
import sqlite3
from datetime import date, timedelta
from typing import Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, Cookie, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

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
from src.services.course_service import get_open_sections, search_courses
from src.services.enrollment_service import (
    CancellationError,
    EnrollmentCancellationService,
)
from src.services.registration_service import RegistrationError, RegistrationService
from src.services.schedule_tuition_service import ScheduleTuitionService

from .web_admin import can_manage_sections, denied_admin_panel, render_admin_panel
from .web_report import can_view_report, denied_panel, render_report_panel

router = APIRouter(tags=["Web UI (Python SSR)"])

AUTH_COOKIE_NAME = "dkmh_token"

PERIOD_SLOTS = [
    (1, "sang", "Tiết 1", "07:00 - 07:50"),
    (2, "sang", "Tiết 2", "08:00 - 08:50"),
    (3, "sang", "Tiết 3", "09:00 - 09:50"),
    (4, "sang", "Tiết 4", "10:00 - 10:50"),
    (5, "sang", "Tiết 5", "11:00 - 11:50"),
    (6, "chieu", "Tiết 6", "13:00 - 13:50"),
    (7, "chieu", "Tiết 7", "14:00 - 14:50"),
    (8, "chieu", "Tiết 8", "15:00 - 15:50"),
    (9, "chieu", "Tiết 9", "16:00 - 16:50"),
    (10, "toi", "Tiết 10", "18:00 - 18:50"),
    (11, "toi", "Tiết 11", "19:00 - 19:50"),
    (12, "toi", "Tiết 12", "20:00 - 20:50"),
]

DAYS = [
    (2, "Thứ 2"),
    (3, "Thứ 3"),
    (4, "Thứ 4"),
    (5, "Thứ 5"),
    (6, "Thứ 6"),
    (7, "Thứ 7"),
    (8, "Chủ nhật"),
]


def _esc(val: object) -> str:
    return html.escape(str(val if val is not None else ""))


def _get_db_from_app(request: Request):
    from app.main import get_db

    yield from get_db()


def _current_user(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    try:
        return verify_token(token)
    except InvalidTokenError:
        return None


def _student_scope(conn: sqlite3.Connection, user: dict) -> Optional[int]:
    row = conn.execute("SELECT student_id FROM users WHERE id = ?", (user.get("sub"),)).fetchone()
    return row[0] if row else None


def _may_act_for(conn: sqlite3.Connection, user: dict, student_id: int) -> bool:
    """ADMIN thao tác cho mọi sinh viên; STUDENT chỉ cho hồ sơ của chính mình."""
    role = str(user.get("role", "")).upper()
    return role == "ADMIN" or (role == "STUDENT" and _student_scope(conn, user) == student_id)


def _error_text(exc: Exception) -> str:
    validation = getattr(exc, "validation", None)
    if validation is not None and validation.violations:
        return " ".join(v.message for v in validation.violations)
    return str(exc)


def _week_dates(week_num: int) -> list[tuple[int, str, str]]:
    start = date(2026, 9, 7) + timedelta(days=(week_num - 1) * 7)
    result = []
    for idx, (thu, label) in enumerate(DAYS):
        dt = start + timedelta(days=idx)
        result.append((thu, label, dt.strftime("%d/%m/%Y")))
    return result


def _render_auth_page(msg: str = "", err: str = "") -> str:
    notice = ""
    if msg:
        notice = f'<div class="mb-4 p-3 bg-emerald-50 border border-emerald-200 text-emerald-700 rounded-lg text-sm">{_esc(msg)}</div>'
    elif err:
        notice = f'<div class="mb-4 p-3 bg-rose-50 border border-rose-200 text-rose-700 rounded-lg text-sm">{_esc(err)}</div>'

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Hệ Thống Quản Lý Và Đăng Ký Học Phần</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" />
</head>
<body class="bg-gradient-to-br from-sky-50 to-blue-100 min-h-screen flex flex-col justify-between">

    <!-- HEADER -->
    <header class="bg-[#003366] text-white py-4 px-8 shadow-md flex items-center justify-between">
        <div class="flex items-center gap-3">
            <div class="bg-white/10 p-2 rounded-lg">
                <i class="fa-solid fa-graduation-cap text-2xl"></i>
            </div>
            <div>
                <h1 class="font-bold text-lg tracking-wide uppercase">HỆ THỐNG QUẢN LÝ VÀ ĐĂNG KÝ HỌC PHẦN</h1>
                <p class="text-xs text-sky-200">Student Portal & Course Registration</p>
            </div>
        </div>
        <div class="text-sm text-sky-200 hidden md:block">
            <i class="fa-regular fa-calendar-days mr-1"></i> HK1 (2026 - 2027)
        </div>
    </header>

    <!-- MAIN CONTENT -->
    <main class="container mx-auto px-4 py-12 flex flex-col md:flex-row gap-8 items-center justify-center flex-grow">
        
        <!-- Khung Đăng Nhập -->
        <div class="bg-white w-full max-w-md rounded-xl shadow-2xl overflow-hidden border border-gray-100">
            <div class="bg-[#003366] text-white p-5 flex items-center justify-between relative">
                <span class="font-semibold text-sm tracking-wider">ĐĂNG NHẬP HỆ THỐNG</span>
                <div class="absolute -bottom-6 left-6 bg-white p-3 rounded-xl shadow-lg border border-gray-100">
                    <i class="fa-solid fa-lock text-amber-500 text-xl"></i>
                </div>
            </div>

            <!-- Form Đăng Nhập -->
            <form method="post" action="/web/login" class="p-6 pt-10 space-y-4">
                {notice}
                <div class="relative">
                    <span class="absolute inset-y-0 left-0 flex items-center pl-3.5 text-gray-400">
                        <i class="fa-solid fa-user text-sm"></i>
                    </span>
                    <input id="username" name="username" type="text" required placeholder="Tên tài khoản..." 
                           class="w-full pl-11 pr-4 py-3 bg-gray-50 border border-gray-200 rounded-lg focus:outline-none focus:bg-white focus:ring-2 focus:ring-[#003366] text-sm transition" />
                </div>
                <div class="relative">
                    <span class="absolute inset-y-0 left-0 flex items-center pl-3.5 text-gray-400">
                        <i class="fa-solid fa-key text-amber-500 text-sm"></i>
                    </span>
                    <input id="password" name="password" type="password" required placeholder="Mật khẩu..." 
                           class="w-full pl-11 pr-4 py-3 bg-gray-50 border border-gray-200 rounded-lg focus:outline-none focus:bg-white focus:ring-2 focus:ring-[#003366] text-sm transition" />
                </div>
                <div class="flex items-center justify-between pt-2">
                    <a href="#" class="text-xs text-blue-600 hover:underline">Quên mật khẩu?</a>
                    <button type="submit" class="bg-[#003366] hover:bg-blue-900 text-white font-bold px-7 py-3 rounded-lg shadow-md transition duration-200 text-sm">
                        ĐĂNG NHẬP
                    </button>
                </div>
            </form>
        </div>

        <!-- Khung Thông Báo (Bên phải) -->
        <div class="bg-white w-full md:w-1/2 rounded-xl shadow-lg border border-gray-100 p-8 min-h-[280px] relative">
            <div class="absolute -top-4 left-1/2 transform -translate-x-1/2 bg-white px-6 py-1.5 rounded-full border border-red-200 shadow-sm">
                <span class="text-red-600 font-bold text-xs tracking-wider uppercase flex items-center gap-1.5">
                    <i class="fa-solid fa-bullhorn"></i> THÔNG BÁO MỚI NHẤT
                </span>
            </div>
            <div class="mt-6 text-gray-600 text-sm space-y-3">
                <div class="p-3 bg-sky-50 rounded-lg border-l-4 border-[#003366]">
                    <p class="font-semibold text-gray-800">Đây là dự án tham khảo của nhóm - Unofficial (2026-2027)</p>
                </div>
            </div>
        </div>

    </main>

    <!-- FOOTER -->
    <footer class="text-center py-5 border-t border-gray-200 text-xs text-gray-500 bg-white/60">
        <p class="font-medium">Hệ Thống Quản lý Và Đăng ký Học Phần - Nhóm 15</p>
    </footer>

</body>
</html>"""


@router.get("/", response_class=HTMLResponse)
def web_home(
    request: Request,
    tab: str = Query("info"),
    student_id: Optional[int] = Query(None),
    keyword: str = Query(""),
    week: int = Query(1, ge=1, le=15),
    class_id: str = Query(""),
    msg: str = Query(""),
    err: str = Query(""),
    dkmh_token: Optional[str] = Cookie(default=None),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
) -> HTMLResponse:
    user = _current_user(dkmh_token)
    if not user:
        return HTMLResponse(_render_auth_page(msg=msg, err=err))
    is_admin_portal = bool(getattr(request.app.state, "admin_portal", False))

    students = [
        dict(r)
        for r in conn.execute(
            "SELECT id, student_code, full_name, email, major, academic_year FROM students ORDER BY id"
        ).fetchall()
    ]
    role = str(user.get("role", "")).upper()
    if role == "STUDENT":  # sinh viên chỉ xem hồ sơ của mình
        own_id = _student_scope(conn, user)
        students = [s for s in students if s["id"] == own_id]
    elif role == "ACADEMIC_AFFAIR":  # giống API: giáo vụ chỉ xem báo cáo, không xem hồ sơ sinh viên
        students = []
    active_student = next((s for s in students if s["id"] == student_id), students[0] if students else None)
    active_sid = active_student["id"] if active_student else 0

    summary = None
    if active_student:
        try:
            summary = ScheduleTuitionService(conn).get_personal_schedule_and_tuition(active_sid)
        except Exception:
            summary = None

    total_courses = summary.total_courses if summary else 0
    total_credits = summary.total_credits if summary else 0
    est_tuition = summary.estimated_tuition if summary else 0
    items = summary.items if summary else []

    notice_html = ""
    if msg:
        notice_html = f'<div class="toast success" style="position:static;margin-bottom:12px;">{_esc(msg)}</div>'
    elif err:
        notice_html = f'<div class="toast error" style="position:static;margin-bottom:12px;">{_esc(err)}</div>'

    student_options = (
        "".join(
            f'<option value="{s["id"]}" {"selected" if s["id"] == active_sid else ""}>{_esc(s["full_name"])} ({_esc(s["student_code"])})</option>'
            for s in students
        )
        if students
        else '<option value="">Chưa có sinh viên</option>'
    )

    student_switcher = ""
    if role == "ADMIN":
        student_switcher = f"""
        <form method="get" action="/" class="student-switcher-wrap" style="margin:0;">
          <input type="hidden" name="tab" value="{_esc(tab)}" />
          <label for="student_id" class="topbar-account-label">Sinh viên:</label>
          <select id="student_id" name="student_id" class="student-select">{student_options}</select>
          <button type="submit" class="topbar-reset-btn">Chọn</button>
        </form>
        <span class="topbar-sep">|</span>
        """

    body_html = ""
    if tab == "info" and is_admin_portal:
        tile_css = "display:flex; flex-direction:column; align-items:center; justify-content:center; padding:12px 6px; border:1px solid #cbd5e1; border-radius:8px; background:#f8fafc; text-decoration:none; color:#0f172a; font-size:12px; font-weight:600; text-align:center;"
        ico_css = "display:inline-flex; align-items:center; justify-content:center; width:42px; height:42px; border-radius:8px; background:#0b5fa5; color:#fff; font-size:18px; margin-bottom:6px;"
        body_html = f"""
        <div class="portal-panel">
          <div class="portal-panel-header center">Bảng điều khiển Quản trị viên (Admin)</div>
          <div class="portal-panel-body">
            <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(125px, 140px)); gap:12px;">
              <a href="/?tab=admin" style="{tile_css}"><span style="{ico_css}">&#9881;</span>Lớp học phần &amp; Cổng ĐK</a>
              <a href="/?tab=report" style="{tile_css}"><span style="{ico_css}">&#128202;</span>Báo cáo &amp; Thống kê</a>
              <a href="/?tab=admin_users" style="{tile_css}"><span style="{ico_css}">&#128101;</span>Quản lý Tài khoản</a>
              <a href="/?tab=admin_students" style="{tile_css}"><span style="{ico_css}">&#127891;</span>Quản lý Sinh viên</a>
              <a href="/?tab=admin_courses" style="{tile_css}"><span style="{ico_css}">&#128218;</span>Quản lý Học phần</a>
              <a href="/?tab=admin_notices" style="{tile_css}"><span style="{ico_css}">&#128226;</span>Thông báo hệ thống</a>
              <a href="/?tab=admin_config" style="{tile_css}"><span style="{ico_css}">&#128176;</span>Cấu hình Học phí &amp; Thi</a>
            </div>
          </div>
        </div>"""
    elif tab == "info":
        sys_notice_html = ""
        try:
            n_rows = conn.execute("SELECT title, content FROM system_notices WHERE is_active = 1 ORDER BY id DESC LIMIT 5").fetchall()
            if n_rows:
                sys_notice_html = "".join(
                    f"<div style='margin-bottom:6px;'><strong>&bull; {_esc(r['title'])}:</strong> {_esc(r['content'])}</div>"
                    for r in n_rows
                )
        except Exception:
            sys_notice_html = ""
        if not sys_notice_html:
            sys_notice_html = "Không có thông tin thông báo."
        sv_code = active_student["student_code"] if active_student else "---"
        sv_name = active_student["full_name"] if active_student else "---"
        sv_major = active_student["major"] if active_student else "---"
        body_html = f"""
        <div class="portal-panel" style="margin-bottom:14px;">
          <div class="portal-panel-body" style="display:flex; gap:16px; flex-wrap:wrap; align-items:flex-start;">
            <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(105px, 110px)); max-width:600px; gap:10px;">
              <a href="/?tab=profile&student_id={active_sid}" style="display:flex; flex-direction:column; align-items:center; justify-content:center; padding:12px 6px; border:1px solid #cbd5e1; border-radius:8px; background:#f8fafc; text-decoration:none; color:#0f172a; font-size:12px; font-weight:600; text-align:center;">
                <span style="display:inline-flex; align-items:center; justify-content:center; width:42px; height:42px; border-radius:8px; background:#0b5fa5; color:#fff; font-size:18px; margin-bottom:6px;">&#128100;</span>
                Thông tin sinh viên
              </a>
              <a href="/?tab=reg_info&student_id={active_sid}" style="display:flex; flex-direction:column; align-items:center; justify-content:center; padding:12px 6px; border:1px solid #cbd5e1; border-radius:8px; background:#f8fafc; text-decoration:none; color:#0f172a; font-size:12px; font-weight:600; text-align:center;">
                <span style="display:inline-flex; align-items:center; justify-content:center; width:42px; height:42px; border-radius:8px; background:#0b5fa5; color:#fff; font-size:18px; margin-bottom:6px;">&#128221;</span>
                Đăng ký học phần
              </a>
              <a href="/?tab=timetable&student_id={active_sid}&week={week}" style="display:flex; flex-direction:column; align-items:center; justify-content:center; padding:12px 6px; border:1px solid #cbd5e1; border-radius:8px; background:#f8fafc; text-decoration:none; color:#0f172a; font-size:12px; font-weight:600; text-align:center;">
                <span style="display:inline-flex; align-items:center; justify-content:center; width:42px; height:42px; border-radius:8px; background:#0b5fa5; color:#fff; font-size:18px; margin-bottom:6px;">&#128197;</span>
                Thời khóa biểu
              </a>
              <a href="/?tab=results&student_id={active_sid}" style="display:flex; flex-direction:column; align-items:center; justify-content:center; padding:12px 6px; border:1px solid #cbd5e1; border-radius:8px; background:#f8fafc; text-decoration:none; color:#0f172a; font-size:12px; font-weight:600; text-align:center;">
                <span style="display:inline-flex; align-items:center; justify-content:center; width:42px; height:42px; border-radius:8px; background:#0b5fa5; color:#fff; font-size:18px; margin-bottom:6px;">&#128202;</span>
                Kết quả học tập
              </a>
              <a href="/?tab=exams&student_id={active_sid}" style="display:flex; flex-direction:column; align-items:center; justify-content:center; padding:12px 6px; border:1px solid #cbd5e1; border-radius:8px; background:#f8fafc; text-decoration:none; color:#0f172a; font-size:12px; font-weight:600; text-align:center;">
                <span style="display:inline-flex; align-items:center; justify-content:center; width:42px; height:42px; border-radius:8px; background:#0b5fa5; color:#fff; font-size:18px; margin-bottom:6px;">&#128198;</span>
                Xem lịch thi
              </a>
              <a href="/?tab=tuition&student_id={active_sid}" style="display:flex; flex-direction:column; align-items:center; justify-content:center; padding:12px 6px; border:1px solid #cbd5e1; border-radius:8px; background:#f8fafc; text-decoration:none; color:#0f172a; font-size:12px; font-weight:600; text-align:center;">
                <span style="display:inline-flex; align-items:center; justify-content:center; width:42px; height:42px; border-radius:8px; background:#0b5fa5; color:#fff; font-size:18px; margin-bottom:6px;">&#128176;</span>
                Học phí
              </a>
            </div>
            <div style="flex:1; min-width:240px; border:1px solid #cbd5e1; border-radius:8px; padding:12px 14px; background:#fff;">
              <div style="display:inline-block; background:#1e5aa8; color:#fff; font-size:12px; font-weight:600; padding:3px 10px; border-radius:4px; margin-bottom:8px;">Thông báo</div>
              <div style="font-size:13px; color:#475569;">{sys_notice_html}</div>
            </div>
          </div>
        </div>"""
    elif tab == "profile":
        import json as _json
        cols_st = {r[1] for r in conn.execute("PRAGMA table_info(students)")}
        prof = {}
        if active_student and "profile_json" in cols_st:
            raw_p = conn.execute("SELECT profile_json FROM students WHERE id = ?", (active_sid,)).fetchone()
            if raw_p and raw_p[0]:
                try:
                    prof = _json.loads(raw_p[0])
                except Exception:
                    prof = {}
        sv_code = active_student["student_code"] if active_student else (user.get("student_code") or "")
        sv_name = active_student["full_name"] if active_student else (user.get("full_name") or "")
        sv_major = (active_student["major"] or "Sư phạm Tin học") if active_student else "Sư phạm Tin học"
        sv_cls = (active_student.get("class_group") or "") if active_student else ""
        sv_mail = (active_student.get("email") or "") if active_student else ""

        def _pv(k, default=""):
            return _esc(str(prof.get(k, default)))

        inp_css = "width:100%; padding:6px 10px; border:1px solid #cbd5e1; border-radius:4px; font-size:13px;"
        lbl_css = "font-size:12.5px; color:#334155; font-weight:600; text-align:right; padding-right:8px;"
        body_html = f"""
        <div class="portal-panel">
          <div class="portal-panel-header center">Thông tin sinh viên</div>
          <div class="portal-panel-body">
            <form method="post" action="/web/student/profile">
              <div style="display:grid; grid-template-columns:130px 1fr 130px 1fr; gap:12px 14px; align-items:center;">
                <label style="{lbl_css}">Mã sinh viên</label>
                <input type="text" name="student_code" value="{_esc(sv_code)}" placeholder="VD: 25S102000" required style="{inp_css}" />
                <label style="{lbl_css}">Họ và tên</label>
                <input type="text" name="full_name" value="{_esc(sv_name)}" required style="{inp_css}" />

                <label style="{lbl_css}">Giới tính</label>
                <select name="gender" style="{inp_css}">
                  <option value="Nam" {"selected" if prof.get("gender", "Nam") == "Nam" else ""}>Nam</option>
                  <option value="Nữ" {"selected" if prof.get("gender") == "Nữ" else ""}>Nữ</option>
                </select>
                <label style="{lbl_css}">Ngày sinh</label>
                <input type="text" name="dob" value="{_pv("dob")}" placeholder="dd/mm/yyyy" style="{inp_css}" />

                <label style="{lbl_css}">Ngành học</label>
                <input type="text" name="major" value="{_esc(sv_major)}" style="{inp_css}" />
                <label style="{lbl_css}">Lớp sinh hoạt</label>
                <input type="text" name="class_group" value="{_esc(sv_cls)}" placeholder="VD: 25S102" style="{inp_css}" />

                <label style="{lbl_css}">Số điện thoại</label>
                <input type="text" name="phone" value="{_pv("phone")}" placeholder="VD: 0912345678" style="{inp_css}" />
                <label style="{lbl_css}">Email</label>
                <input type="email" name="email" value="{_esc(sv_mail)}" placeholder="sv@example.com" style="{inp_css}" />

                <label style="{lbl_css}">Địa chỉ</label>
                <input type="text" name="address" value="{_pv("address")}" placeholder="Số nhà, đường, quận/huyện, tỉnh/thành phố..." style="{inp_css} grid-column:span 3;" />
              </div>
              <div style="margin-top:16px; display:flex; gap:10px; justify-content:flex-end;">
                <button type="submit" class="btn btn-sm btn-primary">Lưu thông tin</button>
              </div>
            </form>
          </div>
        </div>"""
    elif tab == "reg_info":
        body_html = f"""
        <div class="portal-panel">
          <div class="portal-panel-header center">Thông tin đăng ký học phần</div>
          <table class="info-kv-table">
            <tbody>
              <tr><th>Thời gian đăng ký chính thức:</th><td>24-08-2026 00:00:00 đến 29-08-2026 00:00:00</td></tr>
              <tr><th>Thời gian đóng học phí:</th><td>03-09-2026 00:00:00 đến 09-10-2026 00:00:00</td></tr>
              <tr><th>Nơi đóng học phí:</th><td>trực tuyến</td></tr>
              <tr><th>Số tín chỉ đăng ký tối đa:</th><td>24</td></tr>
              <tr><th>Cho phép trùng thời khóa biểu:</th><td>Không được phép</td></tr>
              <tr><th>Kiểm tra tiên quyết:</th><td>Không kiểm tra</td></tr>
            </tbody>
          </table>
        </div>
        <div style="margin-top:14px; display:flex; justify-content:flex-end; gap:10px;">
          <a class="btn btn-sm btn-outline" href="/?tab=info&student_id={active_sid}" style="text-decoration:none;">&larr; Quay lại</a>
          <a class="btn btn-sm btn-primary" href="/?tab=register&student_id={active_sid}" style="text-decoration:none; padding:8px 18px; font-size:13.5px;">Đăng ký học phần &rarr;</a>
        </div>"""
    elif tab == "results":
        ar_cols = {r[1] for r in conn.execute("PRAGMA table_info(academic_records)")}
        sem_col = "ar.semester" if "semester" in ar_cols else "'2025-1'"
        grade_col = "ar.grade" if "grade" in ar_cols else "0.0"
        pass_col = "ar.passed" if "passed" in ar_cols else "1"
        rows = conn.execute(
            f"""
            SELECT c.course_code, c.course_name, c.credits, {sem_col} AS sem, {grade_col} AS grade, {pass_col} AS passed
            FROM academic_records ar
            JOIN courses c ON ar.course_id = c.id
            WHERE ar.student_id = ?
            ORDER BY sem ASC, c.course_code ASC
            """,
            (active_sid,),
        ).fetchall()

        def _to_g4(g10):
            if g10 is None:
                return (0.0, "-")
            if g10 >= 8.5: return (4.0, "A")
            if g10 >= 7.0: return (3.0, "B")
            if g10 >= 5.5: return (2.0, "C")
            if g10 >= 4.0: return (1.0, "D")
            return (0.0, "F")

        by_sem = {}
        for r in rows:
            sem_key = str(r["sem"] or "2025-1")
            by_sem.setdefault(sem_key, []).append(r)

        cum_credits = 0
        cum_passed = 0
        cum_w10 = 0.0
        cum_w4 = 0.0
        sem_blocks = ""

        for sem_key, items_sem in by_sem.items():
            parts = sem_key.split("-")
            sem_title = f"Học kỳ: {parts[1]} - năm học: {parts[0]} - {int(parts[0])+1}" if len(parts) == 2 and parts[0].isdigit() else f"Học kỳ: {sem_key}"
            tr_html = ""
            sem_cr = 0
            sem_passed = 0
            sem_w10 = 0.0
            sem_w4 = 0.0
            for idx, r in enumerate(items_sem, 1):
                cr = int(r["credits"] or 0)
                g10 = float(r["grade"]) if r["grade"] is not None else None
                g4, letter = _to_g4(g10)
                is_pass = bool(r["passed"]) and (g10 is None or g10 >= 4.0)
                sem_cr += cr
                if is_pass:
                    sem_passed += cr
                if g10 is not None:
                    sem_w10 += g10 * cr
                    sem_w4 += g4 * cr
                tr_html += f"""
                <tr>
                  <td style="text-align:center;">{idx}</td>
                  <td><strong>{_esc(r["course_code"])}</strong></td>
                  <td>{_esc(r["course_name"])}</td>
                  <td style="text-align:center;">{cr}</td>
                  <td style="text-align:center;">{f"{g10:.1f}" if g10 is not None else ""}</td>
                  <td style="text-align:center;">{f"{g4:.2f}" if g10 is not None else ""}</td>
                  <td style="text-align:center;">{letter}</td>
                  <td style="text-align:center;">{"*" if is_pass else "Chưa đạt"}</td>
                </tr>"""

            cum_credits += sem_cr
            cum_passed += sem_passed
            cum_w10 += sem_w10
            cum_w4 += sem_w4
            gpa10 = (sem_w10 / sem_cr) if sem_cr else 0.0
            gpa4 = (sem_w4 / sem_cr) if sem_cr else 0.0
            cgpa10 = (cum_w10 / cum_credits) if cum_credits else 0.0
            cgpa4 = (cum_w4 / cum_credits) if cum_credits else 0.0

            sem_blocks += f"""
            <div style="margin-bottom:20px;">
              <div style="display:inline-block; background:#1e5aa8; color:#fff; font-size:12.5px; font-weight:600; padding:4px 12px; border-radius:4px 4px 0 0;">{sem_title}</div>
              <table class="data-table" style="width:100%; border-collapse:collapse;">
                <thead>
                  <tr>
                    <th style="width:45px; text-align:center;">Stt</th>
                    <th style="width:100px;">Mã HP</th>
                    <th>Tên học phần</th>
                    <th style="width:70px; text-align:center;">Tín chỉ</th>
                    <th style="width:100px; text-align:center;">Thang điểm 10</th>
                    <th style="width:100px; text-align:center;">Thang điểm 4</th>
                    <th style="width:100px; text-align:center;">Thang điểm chữ</th>
                    <th style="width:80px; text-align:center;">Tích lũy</th>
                  </tr>
                </thead>
                <tbody>{tr_html}</tbody>
              </table>
              <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px 24px; padding:10px 14px; background:#f8fafc; border:1px solid #e2e8f0; border-top:none; font-size:13px;">
                <div>Tổng số tín chỉ học kỳ: <strong>{sem_cr:.2f}</strong></div>
                <div>Số tín chỉ tích lũy: <strong>{cum_passed}</strong></div>
                <div>Điểm trung bình học kỳ hệ 10: <strong>{gpa10:.2f}</strong></div>
                <div>Điểm trung bình học kỳ hệ 4: <strong>{gpa4:.2f}</strong></div>
                <div>Điểm trung bình tích lũy hệ 10: <strong>{cgpa10:.2f}</strong></div>
                <div>Điểm trung bình tích lũy hệ 4: <strong>{cgpa4:.2f}</strong></div>
              </div>
            </div>"""

        if not sem_blocks:
            sem_blocks = '<div class="empty-state" style="padding:24px; text-align:center;">Chưa có dữ liệu kết quả học tập cho sinh viên này.</div>'

        body_html = f"""
        <div class="portal-panel">
          <div class="portal-panel-header center">Kết quả học tập sinh viên</div>
          <div class="portal-panel-body">{sem_blocks}</div>
        </div>"""
    elif tab == "exams":
        exam_rows = ""
        exam_slots = ["07:30 - 09:00", "09:30 - 11:00", "13:30 - 15:00", "15:30 - 17:00"]
        for idx, it in enumerate(items, 1):
            day_num = 15 + ((idx - 1) * 2) % 15
            exam_date = f"{day_num:02d}/06/2026"
            exam_time = exam_slots[(idx - 1) % len(exam_slots)]
            exam_room = f"P.{301 + (idx % 8)}"
            exam_rows += f"""
            <tr>
              <td style="text-align:center;">{idx}</td>
              <td><strong>{_esc(it.course_code)}</strong></td>
              <td>{_esc(it.course_name)}</td>
              <td style="text-align:center;">{it.credits}</td>
              <td style="text-align:center;">{exam_date}</td>
              <td style="text-align:center;">{exam_time}</td>
              <td style="text-align:center;">{exam_room}</td>
              <td style="text-align:center;">Tự luận / Vấn đáp</td>
            </tr>"""
        if not exam_rows:
            exam_rows = '<tr><td colspan="8" class="empty-state">Chưa có lịch thi (sinh viên chưa đăng ký học phần nào).</td></tr>'

        body_html = f"""
        <div class="portal-panel">
          <style>@media print {{ .portal-topbar, .portal-subnav, .portal-footer, .no-print {{ display:none !important; }} body {{ background:#fff !important; }} .portal-panel {{ box-shadow:none !important; border:1px solid #94a3b8 !important; }} }}</style>
          <div class="portal-panel-header">
            <span>Lịch thi học kỳ 1 (2026 - 2027)</span>
            <button type="button" onclick="window.print()" class="btn btn-sm btn-outline no-print" style="background:#fff; color:#0b5fa5;">&#128424; In lịch thi</button>
          </div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead>
                <tr>
                  <th style="width:45px; text-align:center;">Stt</th>
                  <th style="width:100px;">Mã HP</th>
                  <th>Tên học phần</th>
                  <th style="width:70px; text-align:center;">Tín chỉ</th>
                  <th style="width:110px; text-align:center;">Ngày thi</th>
                  <th style="width:120px; text-align:center;">Giờ thi</th>
                  <th style="width:90px; text-align:center;">Phòng thi</th>
                  <th style="width:140px; text-align:center;">Hình thức thi</th>
                </tr>
              </thead>
              <tbody>{exam_rows}</tbody>
            </table>
          </div>
        </div>"""
    elif tab == "tuition":
        def _vnd(val):
            return f"{int(val):,}".replace(",", ".")

        unit_price = (est_tuition // total_credits) if total_credits > 0 and est_tuition > 0 else 500000
        tuition_rows = ""
        total_fee = 0
        for idx, it in enumerate(items, 1):
            fee = int(it.credits) * int(unit_price)
            total_fee += fee
            tuition_rows += f"""
            <tr>
              <td style="text-align:center;">{idx}</td>
              <td style="text-align:center;">CTĐT1</td>
              <td><strong>{_esc(it.course_code)}</strong></td>
              <td>{_esc(it.course_name)}</td>
              <td style="text-align:center;">{it.credits}</td>
              <td style="text-align:right;">{_vnd(unit_price)}</td>
              <td style="text-align:center;">100</td>
              <td style="text-align:right;"><strong>{_vnd(fee)}</strong></td>
            </tr>"""
        if not tuition_rows:
            tuition_rows = '<tr><td colspan="8" class="empty-state">Chưa có học phần nào được đăng ký trong học kỳ này.</td></tr>'

        sv_major_str = (active_student["major"] or "") if active_student else ""
        is_pedagogy = "sư phạm" in sv_major_str.lower()
        discount_fee = total_fee if is_pedagogy else 0
        remain_fee = max(0, total_fee - discount_fee)

        body_html = f"""
        <div class="portal-panel">
          <div class="portal-panel-header center">Học phí học kỳ 1 (Năm học: 2026 - 2027)</div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead>
                <tr>
                  <th style="width:45px; text-align:center;">Stt</th>
                  <th style="width:85px; text-align:center;">Khung CTĐT</th>
                  <th style="width:105px;">Mã học phần</th>
                  <th>Tên học phần</th>
                  <th style="width:75px; text-align:center;">ĐVHT/TC</th>
                  <th style="width:140px; text-align:right;">Đơn giá/TC (VNĐ)</th>
                  <th style="width:110px; text-align:center;">% tính phí</th>
                  <th style="width:130px; text-align:right;">Học phí (VNĐ)</th>
                </tr>
              </thead>
              <tbody>{tuition_rows}</tbody>
            </table>
            <div style="display:flex; justify-content:flex-end; padding:14px 18px; background:#f8fafc; border-top:1px solid #e2e8f0;">
              <div style="min-width:320px; font-size:13.5px; line-height:1.8;">
                <div style="display:flex; justify-content:space-between;"><span>Tổng phí học phần (VNĐ):</span><strong>{_vnd(total_fee)}</strong></div>
                <div style="display:flex; justify-content:space-between;"><span>Tổng phí miễn giảm (VNĐ):</span><strong>{_vnd(discount_fee)}</strong></div>
                <div style="display:flex; justify-content:space-between;"><span>Tổng đã đóng (VNĐ):</span><strong>0</strong></div>
                <div style="display:flex; justify-content:space-between; border-top:1px solid #cbd5e1; margin-top:4px; padding-top:4px; color:#0b3b60;"><span>Còn lại phải đóng (VNĐ):</span><strong>{_vnd(remain_fee)}</strong></div>
              </div>
            </div>
          </div>
        </div>"""
    elif tab == "register":
        courses = search_courses(db=conn, keyword=keyword)
        sv_year = None
        if active_student and active_student["student_code"][:2].isdigit():
            sv_year = 26 - int(active_student["student_code"][:2]) + 1
        sections = get_open_sections(db=conn, semester="2026-1", study_year=sv_year)
        registered_section_ids = {it.section_id for it in items}

        section_rows = ""
        for sec in sections:
            if keyword and keyword.lower() not in (sec.get("course_code", "") + sec.get("course_name", "") + sec.get("lecturer", "")).lower():
                continue
            sid = sec["section_id"]
            is_reg = sid in registered_section_ids
            is_full = sec["enrolled_count"] >= sec["max_capacity"]
            if is_reg:
                action_btn = (
                    f'<form method="post" action="/web/cancel" style="margin:0;">'
                    f'<input type="hidden" name="student_id" value="{active_sid}" />'
                    f'<input type="hidden" name="section_id" value="{sid}" />'
                    f'<button type="submit" class="btn btn-sm btn-danger-outline">Hủy ĐK</button></form>'
                )
            else:
                disabled = "disabled" if (is_full or not active_student) else ""
                btn_text = "Hết chỗ" if is_full else "Đăng ký"
                action_btn = (
                    f'<form method="post" action="/web/enroll" style="margin:0;">'
                    f'<input type="hidden" name="student_id" value="{active_sid}" />'
                    f'<input type="hidden" name="section_id" value="{sid}" />'
                    f'<button type="submit" class="btn btn-sm btn-primary" {disabled}>{btn_text}</button></form>'
                )
            section_rows += f"""
            <tr>
              <td><code>{_esc(sec['section_code'])}</code></td>
              <td><strong>{_esc(sec['course_code'])}</strong> - {_esc(sec['course_name'])}</td>
              <td>{_esc(sec['credits'])} TC</td>
              <td>{_esc(sec['lecturer'])}</td>
              <td>{_esc(sec['schedule'])}</td>
              <td>{_esc(sec['room'])}</td>
              <td>{sec['enrolled_count']}/{sec['max_capacity']}</td>
              <td>{action_btn}</td>
            </tr>"""

        if not section_rows:
            section_rows = '<tr><td colspan="8" class="empty-state">Không có lớp học phần nào.</td></tr>'

        body_html = f"""
        <div class="portal-panel">
          <div class="portal-panel-header">
            <span>Đăng ký học phần ({len(sections)} môn)</span>
            <span>Tổng tín chỉ: {total_credits} / 24 TC</span>
          </div>
          <form method="get" action="/" class="filter-bar">
            <input type="hidden" name="tab" value="register" />
            <input type="hidden" name="student_id" value="{active_sid}" />
            <div class="filter-field search">
              <label for="kw">Tìm kiếm (Mã môn, Tên môn, Giảng viên)</label>
              <input id="kw" name="keyword" class="form-control" type="text" value="{_esc(keyword)}" placeholder="VD: INF04123, Cấu trúc dữ liệu..." />
            </div>
            <button type="submit" class="btn btn-primary">Lọc</button>
            <a href="/?tab=register&student_id={active_sid}" class="btn btn-outline" style="text-decoration:none;">Đặt lại</a>
          </form>
          <div class="data-table-wrap">
            <table class="data-table">
              <thead>
                <tr><th>Mã lớp</th><th>Môn học</th><th>Tín chỉ</th><th>Giảng viên</th><th>Lịch học</th><th>Phòng</th><th>Sĩ số</th><th>Thao tác</th></tr>
              </thead>
              <tbody>{section_rows}</tbody>
            </table>
          </div>
        </div>"""
    else:
        week_days = _week_dates(week)
        cell_map = {}
        for it in items:
            span = max(1, it.end_period - it.start_period + 1)
            cell_map[(it.day_of_week, it.start_period)] = (span, it)
            for t in range(it.start_period + 1, it.end_period + 1):
                cell_map[(it.day_of_week, t)] = "OCCUPIED"

        def build_rows(sess_key: str, sess_label: str, start_t: int, end_t: int) -> str:
            slots = [p for p in PERIOD_SLOTS if start_t <= p[0] <= end_t]
            rows_html = ""
            for idx, (tiet, _, label, time_str) in enumerate(slots):
                row_cls = ' class="session-divider-top"' if idx == 0 and sess_key != "sang" else ""
                sess_td = (
                    f'<td class="session-vertical-cell session-{sess_key}" rowspan="{len(slots)}">{sess_label}</td>'
                    if idx == 0
                    else ""
                )
                day_tds = ""
                for thu, _, _ in week_days:
                    entry = cell_map.get((thu, tiet))
                    if entry == "OCCUPIED":
                        continue
                    if not entry:
                        day_tds += '<td class="tt-cell-empty"></td>'
                    else:
                        span, it = entry
                        day_tds += f"""
                        <td class="tt-cell-filled" rowspan="{span}">
                          <div class="tt-block type-lt" style="min-height:{span * 54 - 8}px;">
                            <div>
                              <span class="tt-block-code">{_esc(it.course_code)}</span>
                              <div class="tt-block-title">{_esc(it.course_name)}</div>
                            </div>
                            <div class="tt-block-meta">
                              <div>Phòng: <strong>{_esc(it.room)}</strong></div>
                              <div>GV: {_esc(it.lecturer)}</div>
                            </div>
                            <div class="tt-block-footer">
                              <span>Tiết {it.start_period}–{it.end_period}</span>
                              <span>{it.credits} TC &bull; {_esc(it.section_code)}</span>
                            </div>
                          </div>
                        </td>"""
                rows_html += f"""
                <tr{row_cls}>
                  {sess_td}
                  <td class="period-label-cell"><div class="period-num">{label}</div><div class="period-time">{time_str}</div></td>
                  {day_tds}
                </tr>"""
            return rows_html

        day_headers = "".join(
            f'<th><span class="th-day-name">{label}</span><span class="th-day-date">{dt_str}</span></th>'
            for _, label, dt_str in week_days
        )
        prev_w = max(1, week - 1)
        next_w = min(15, week + 1)
        body_html = f"""
        <div class="portal-panel">
          <div class="portal-panel-header">
            <span>Thời khóa biểu tuần {week} ({week_days[0][2]} - {week_days[6][2]})</span>
            <span>{total_courses} học phần &bull; {total_credits}/24 TC &bull; Học phí tạm tính: {est_tuition:,} đ</span>
          </div>
          <div class="timetable-toolbar">
            <div class="week-controls">
              <a class="btn btn-sm btn-outline" href="/?tab=timetable&student_id={active_sid}&week={prev_w}" style="text-decoration:none;">&larr; Tuần trước</a>
              <span class="status-pill">Tuần {week} / 15</span>
              <a class="btn btn-sm btn-outline" href="/?tab=timetable&student_id={active_sid}&week={next_w}" style="text-decoration:none;">Tuần sau &rarr;</a>
              <span style="font-size:12px;color:#64748b;">(Nhấn Ctrl+P để in thời khóa biểu)</span>
            </div>
          </div>
          <div class="timetable-scroll">
            <table class="timetable-table">
              <thead>
                <tr><th class="col-session">Buổi</th><th class="col-period">Tiết học</th>{day_headers}</tr>
              </thead>
              <tbody>
                {build_rows('sang', 'Buổi sáng', 1, 5)}
                {build_rows('chieu', 'Buổi chiều', 6, 9)}
                {build_rows('toi', 'Buổi tối', 10, 12)}
              </tbody>
            </table>
          </div>
        </div>"""

    page_status = 200
    if tab == "report":
        if can_view_report(user):
            body_html = render_report_panel(conn, class_id, active_sid)
        else:
            body_html = denied_panel()
            page_status = 403
    report_active_class = "active" if tab == "report" else ""
    report_nav = (
        f'<a href="/?tab=report&student_id={active_sid}" class="nav-tab {report_active_class}" '
        'style="text-decoration:none;">Báo cáo lớp học phần</a>'
        if can_view_report(user)
        else ""
    )

    if tab == "admin":
        if can_manage_sections(user):
            body_html = render_admin_panel(dkmh_token or "")
        else:
            body_html = denied_admin_panel()
            page_status = 403
    admin_nav = (
        f'<a href="/?tab=admin&student_id={active_sid}" class="nav-tab {"active" if tab == "admin" else ""}" '
        'style="text-decoration:none;">Quản trị (Admin)</a>'
        if can_manage_sections(user)
        else ""
    )
    # Trang quản trị chứa token của chính người dùng: không cho trình duyệt/proxy lưu lại.
    page_headers = {"Cache-Control": "no-store"} if tab == "admin" else None

    resp = HTMLResponse(f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Hệ Thống Quản lý Và Đăng ký Học Phần - Nhóm 15</title>
  <link rel="stylesheet" href="/css/styles.css" />
</head>
<body>
  <header class="portal-topbar">
    <div class="topbar-inner">
      <div class="topbar-left"><span class="portal-badge">Hệ: Đại học (Tín chỉ) &nbsp; NH: 2026-2027 &nbsp; HK: 1</span></div>
      <div class="topbar-right">
        <span style="font-size:12.5px;">{_esc(f"{active_student['full_name']} ({active_student['student_code']}) - Sinh viên") if (role == "STUDENT" and active_student) else f"{_esc(user.get('username'))} ({_esc(user.get('role'))})"}</span>
        <form method="post" action="/web/logout" style="margin:0;">
          <button type="submit" class="topbar-reset-btn">Đăng xuất</button>
        </form>
      </div>
    </div>
  </header>
  <nav class="portal-subnav">
    <div class="subnav-inner">
      <div class="nav-tabs">
        {('<a href="/" class="nav-tab" style="text-decoration:none;">&larr; Trang Quản trị</a>' if tab != 'info' else '<span class="nav-tab active">Cổng Quản trị (Admin)</span>') if is_admin_portal else (('<a href="/?tab=info&student_id=' + str(active_sid) + '" class="nav-tab" style="text-decoration:none;">&larr; Trang thông tin</a>' if tab != 'info' else '') + report_nav + admin_nav)}
      </div>
      {'<div class="nav-credit-status"><span class="status-pill">Đã ĐK: ' + str(total_courses) + ' môn &bull; ' + str(total_credits) + ' / 24 tín chỉ</span></div>' if (not is_admin_portal and tab in ('register', 'reg_info', 'timetable')) else ''}
    </div>
  </nav>
  <main class="main-container">
    {notice_html}
    {body_html}
  </main>
  <footer class="portal-footer"><span> Hệ Thống Quản lý Và Đăng ký Học Phần - Nhóm 15 </span></footer>
</body>
</html>""", status_code=page_status, headers=page_headers)
    resp.set_cookie(AUTH_COOKIE_NAME, issue_token({**user, "id": user.get("id", user.get("sub"))}), max_age=300, httponly=True, samesite="lax")
    return resp


@router.post("/web/login")
def web_login(
    username: str = Form(...),
    password: str = Form(...),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    try:
        user = AuthService(conn).authenticate(username, password)
        token = issue_token(user)
    except (InvalidCredentialsError, AccountLockedError, UserNotFoundError) as exc:
        return RedirectResponse(f"/?auth=login&err={quote_plus(str(exc))}", status_code=303)
    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(AUTH_COOKIE_NAME, token, max_age=300, httponly=True, samesite="lax")
    return resp


@router.post("/web/register")
def web_register(
    full_name: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    try:
        user = AuthService(conn).register_user(
            username=username,
            password=password,
            full_name=full_name,
            role="STUDENT",
        )
        token = issue_token(user)
    except (UserAlreadyExistsError, ValueError) as exc:
        return RedirectResponse(f"/?auth=register&err={quote_plus(str(exc))}", status_code=303)
    resp = RedirectResponse("/?msg=" + quote_plus("Đăng ký tài khoản thành công!"), status_code=303)
    resp.set_cookie(AUTH_COOKIE_NAME, token, max_age=300, httponly=True, samesite="lax")
    return resp


@router.post("/web/student/profile")
async def web_save_student_profile(
    request: Request,
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    import json as _json
    token = request.cookies.get(AUTH_COOKIE_NAME)
    if not token:
        return RedirectResponse("/?auth=login", status_code=303)
    try:
        user = verify_token(token)
    except Exception:
        return RedirectResponse("/?auth=login", status_code=303)

    form = await request.form()
    code = str(form.get("student_code", "")).strip().upper()
    name = str(form.get("full_name", "")).strip()
    mail = str(form.get("email", "")).strip() or f"{code.lower()}@student.edu.vn"
    cls = str(form.get("class_group", "")).strip()
    maj = str(form.get("major", "")).strip() or "Sư phạm Tin học"
    acad_year = (26 - int(code[:2]) + 1) if code[:2].isdigit() else 1

    cols_st = {r[1] for r in conn.execute("PRAGMA table_info(students)")}
    if "profile_json" not in cols_st:
        conn.execute("ALTER TABLE students ADD COLUMN profile_json TEXT DEFAULT '{}'")

    extra_keys = ("gender", "dob", "phone", "address")
    prof_data = {k: str(form.get(k, "")).strip() for k in extra_keys}
    prof_str = _json.dumps(prof_data, ensure_ascii=False)

    sid = user.get("student_id")
    if sid:
        conn.execute(
            "UPDATE students SET student_code=?, full_name=?, email=?, class_group=?, major=?, academic_year=?, profile_json=? WHERE id=?",
            (code, name, mail, cls, maj, acad_year, prof_str, sid),
        )
    else:
        row = conn.execute("SELECT id FROM students WHERE student_code = ?", (code,)).fetchone()
        if row:
            sid = row[0]
            conn.execute(
                "UPDATE students SET full_name=?, email=?, class_group=?, major=?, academic_year=?, profile_json=? WHERE id=?",
                (name, mail, cls, maj, acad_year, prof_str, sid),
            )
        else:
            cur = conn.execute(
                "INSERT INTO students (student_code, full_name, email, class_group, academic_year, major, profile_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (code, name, mail, cls, acad_year, maj, prof_str),
            )
            sid = cur.lastrowid
        conn.execute("UPDATE users SET student_id = ? WHERE id = ?", (sid, user["id"]))

    conn.execute("UPDATE users SET full_name = ?, student_code = ? WHERE id = ?", (name, code, user["id"]))
    conn.commit()
    return RedirectResponse(f"/?tab=profile&student_id={sid}&msg=" + quote_plus("Đã lưu thông tin sinh viên."), status_code=303)


@router.post("/web/logout")
def web_logout():
    resp = RedirectResponse("/?msg=" + quote_plus("Đã đăng xuất."), status_code=303)
    resp.delete_cookie(AUTH_COOKIE_NAME)
    return resp


@router.post("/web/enroll")
def web_enroll(
    student_id: int = Form(...),
    section_id: int = Form(...),
    dkmh_token: Optional[str] = Cookie(default=None),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    user = _current_user(dkmh_token)
    if not user:
        return RedirectResponse("/?err=" + quote_plus("Vui lòng đăng nhập để đăng ký học phần."), status_code=303)
    back = f"/?tab=register&student_id={student_id}"
    if not _may_act_for(conn, user, student_id):
        return RedirectResponse(back + "&err=" + quote_plus("Bạn không có quyền đăng ký thay sinh viên này."), status_code=303)
    try:
        RegistrationService(conn).register_course(student_id, section_id)
        return RedirectResponse(back + "&msg=" + quote_plus("Đăng ký học phần thành công."), status_code=303)
    except (RegistrationError, PermissionError, ValueError) as exc:
        # Gồm cả vi phạm tiên quyết / trùng lịch (AC4.1, AC4.2) và cổng đăng ký đóng.
        return RedirectResponse(back + "&err=" + quote_plus(_error_text(exc)), status_code=303)


@router.post("/web/cancel")
def web_cancel(
    student_id: int = Form(...),
    section_id: int = Form(...),
    dkmh_token: Optional[str] = Cookie(default=None),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    user = _current_user(dkmh_token)
    if not user:
        return RedirectResponse("/?err=" + quote_plus("Vui lòng đăng nhập để hủy đăng ký."), status_code=303)
    if not _may_act_for(conn, user, student_id):
        return RedirectResponse(
            f"/?tab=register&student_id={student_id}&err=" + quote_plus("Bạn không có quyền hủy thay sinh viên này."),
            status_code=303,
        )
    try:
        res = EnrollmentCancellationService(conn).cancel_enrollment(student_id, section_id)
        return RedirectResponse(f"/?tab=register&student_id={student_id}&msg=" + quote_plus(res.message), status_code=303)
    except (CancellationError, PermissionError) as exc:
        return RedirectResponse(f"/?tab=register&student_id={student_id}&err=" + quote_plus(str(exc)), status_code=303)
