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
    course_code: str = Query(""),
    week: int = Query(1, ge=1, le=15),
    class_id: str = Query(""),
    msg: str = Query(""),
    err: str = Query(""),
    dkmh_token: Optional[str] = Cookie(default=None),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
) -> HTMLResponse:
    if tab == "results":
        return RedirectResponse("/web/student/results?" + str(request.url.query), status_code=303)
    cur_nh, cur_hk = "2026-2027", "1"
    try:
        t_rows = {
            r[0]: r[1]
            for r in conn.execute(
                "SELECT key, value FROM system_config WHERE key IN ('active_academic_year', 'active_semester')"
            ).fetchall()
        }
        cur_nh = t_rows.get("active_academic_year") or "2026-2027"
        cur_hk = t_rows.get("active_semester") or "1"
    except Exception:
        pass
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
        exam_user = _current_user(request.cookies.get(AUTH_COOKIE_NAME)) or {}
        if str(exam_user.get("role", "")).upper() == "ADMIN":
            exam_sid = request.query_params.get("student_id")
        else:
            exam_sid = _student_scope(conn, exam_user)
        try:
            sbd = dict(conn.execute(
                """SELECT c.course_code, e.exam_stt FROM enrollments e
                   JOIN class_sections cs ON cs.id = e.section_id
                   JOIN courses c ON c.id = cs.course_id
                   WHERE e.student_id = ? AND e.status IN ('ENROLLED', 'REGISTERED')""",
                (exam_sid,),
            ).fetchall())
        except sqlite3.OperationalError:
            sbd = {}
        exam_rows = ""
        idx = 0
        for it in items:
            try:
                found = conn.execute(
                    """SELECT es.exam_date, es.exam_time, es.exam_room, es.exam_format
                       FROM exam_schedules es JOIN courses c ON c.id = es.course_id
                       WHERE c.course_code = ?""",
                    (it.course_code,),
                ).fetchall()
            except sqlite3.OperationalError:
                found = []
            for ex in found or [None]:
                idx += 1
                cells = "".join(f'<td style="text-align:center;">{_esc(str(v or "---"))}</td>' for v in ex) if ex else '<td colspan="4" style="text-align:center; color:#64748b;">Chưa có lịch thi</td>'
                exam_rows += f"""
            <tr>
              <td style="text-align:center;">{_esc(str(sbd.get(it.course_code) or "---"))}</td>
              <td><strong>{_esc(it.course_code)}</strong></td>
              <td>{_esc(it.course_name)}</td>
              <td style="text-align:center;">{it.credits}</td>
              {cells}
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
                  <th style="width:60px; text-align:center;">SBD</th>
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
        sv_year = None
        if active_student and active_student["student_code"][:2].isdigit():
            sv_year = 26 - int(active_student["student_code"][:2]) + 1
        sections = get_open_sections(db=conn, semester="2026-1", study_year=sv_year)
        registered_section_ids = {it.section_id for it in items}
        reg_by_course = {it.course_code: (it.section_id, it.section_code) for it in items}

        grouped = {}
        for sec in sections:
            cc = sec.get("course_code", "")
            if keyword and keyword.lower() not in (cc + " " + sec.get("course_name", "") + " " + sec.get("lecturer", "")).lower():
                continue
            grouped.setdefault(cc, []).append(sec)

        sel_cc = course_code.strip().upper()
        if sel_cc and sel_cc not in grouped:
            sel_cc = ""

        detail_panel = ""
        if sel_cc:
            sec_list = grouped[sel_cc]
            c_name = sec_list[0].get("course_name", "")
            c_credits = sec_list[0].get("credits", 0)
            enrolled_info = reg_by_course.get(sel_cc)

            def _find_conflict(cand_sec):
                cd = cand_sec.get("day_of_week")
                cs = cand_sec.get("start_period")
                ce = cand_sec.get("end_period")
                if cd is None or cs is None or ce is None:
                    return None
                for it in items:
                    if it.course_code == sel_cc:
                        continue
                    if it.day_of_week == cd and max(cs, it.start_period) <= min(ce, it.end_period):
                        return it.course_code
                return None

            sec_trs = ""
            for sec in sec_list:
                sid = sec["section_id"]
                is_reg = sid in registered_section_ids
                is_full = sec["enrolled_count"] >= sec["max_capacity"]
                conflict_cc = None if is_reg else _find_conflict(sec)
                if is_reg:
                    act_btn = (
                        f'<form method="post" action="/web/cancel" style="margin:0;">'
                        f'<input type="hidden" name="student_id" value="{active_sid}" />'
                        f'<input type="hidden" name="section_id" value="{sid}" />'
                        f'<button type="submit" class="btn btn-sm btn-danger-outline">Hủy ĐK</button></form>'
                    )
                    row_bg = ' style="background:#eff6ff;"'
                elif conflict_cc:
                    act_btn = f'<span style="color:#b91c1c; font-size:12px; font-weight:600;">Trùng lịch ({_esc(conflict_cc)})</span>'
                    row_bg = ' style="background:#fef2f2;"'
                elif enrolled_info:
                    disabled = "disabled" if (is_full or not active_student) else ""
                    btn_txt = "Hết chỗ" if is_full else "Đổi sang lớp này"
                    act_btn = (
                        f'<form method="post" action="/web/switch-section" style="margin:0;">'
                        f'<input type="hidden" name="student_id" value="{active_sid}" />'
                        f'<input type="hidden" name="old_section_id" value="{enrolled_info[0]}" />'
                        f'<input type="hidden" name="new_section_id" value="{sid}" />'
                        f'<input type="hidden" name="course_code" value="{_esc(sel_cc)}" />'
                        f'<button type="submit" class="btn btn-sm btn-primary" {disabled}>{btn_txt}</button></form>'
                    )
                    row_bg = ""
                else:
                    disabled = "disabled" if (is_full or not active_student) else ""
                    btn_txt = "Hết chỗ" if is_full else "Đăng ký"
                    act_btn = (
                        f'<form method="post" action="/web/enroll" style="margin:0;">'
                        f'<input type="hidden" name="student_id" value="{active_sid}" />'
                        f'<input type="hidden" name="section_id" value="{sid}" />'
                        f'<button type="submit" class="btn btn-sm btn-primary" {disabled}>{btn_txt}</button></form>'
                    )
                    row_bg = ""
                sec_trs += f"""
                <tr{row_bg}>
                  <td><code>{_esc(sec['section_code'])}</code>{" <span style='color:#1d4ed8;font-size:11.5px;font-weight:700;'>(Đang chọn)</span>" if is_reg else ""}</td>
                  <td>{_esc(sec['lecturer'])}</td>
                  <td>{_esc(sec['schedule'])}</td>
                  <td style="text-align:center;">{_esc(sec['room'])}</td>
                  <td style="text-align:center;">{sec['enrolled_count']}/{sec['max_capacity']}</td>
                  <td style="text-align:center;">{act_btn}</td>
                </tr>"""

            status_note = (
                f'Đang đăng ký lớp <strong>{_esc(enrolled_info[1])}</strong> — bấm <em>Đổi sang lớp này</em> ở lớp khác để chuyển lớp.'
                if enrolled_info else "Chưa đăng ký môn này — chọn 1 lớp bên dưới để đăng ký."
            )
            detail_panel = f"""
            <div class="portal-panel" style="margin-bottom:14px; border:1px solid #0b5fa5;">
              <div class="portal-panel-header">
                <span>Các lớp của học phần: {_esc(sel_cc)} - {_esc(c_name)} ({c_credits} TC)</span>
                <a href="/?tab=register&student_id={active_sid}&keyword={quote_plus(keyword)}" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">Đóng &times;</a>
              </div>
              <div style="padding:8px 14px; font-size:12.5px; color:#334155; background:#f8fafc; border-bottom:1px solid #e2e8f0;">{status_note}</div>
              <div class="portal-panel-body" style="padding:0;">
                <table class="data-table" style="width:100%; border-collapse:collapse;">
                  <thead>
                    <tr>
                      <th style="width:160px;">Mã lớp</th>
                      <th>Giảng viên</th>
                      <th style="width:170px;">Lịch học</th>
                      <th style="width:85px; text-align:center;">Phòng</th>
                      <th style="width:85px; text-align:center;">Sĩ số</th>
                      <th style="width:155px; text-align:center;">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody>{sec_trs}</tbody>
                </table>
              </div>
            </div>"""

        course_rows = ""
        for cc, sec_list in sorted(grouped.items()):
            c_name = sec_list[0].get("course_name", "")
            c_credits = sec_list[0].get("credits", 0)
            enrolled_info = reg_by_course.get(cc)
            if enrolled_info:
                st_html = f'<span style="color:#15803d; font-weight:600;">Đã ĐK: {_esc(enrolled_info[1])}</span>'
                btn_lbl = "Đổi lớp"
                btn_cls = "btn btn-sm btn-outline"
            else:
                st_html = '<span style="color:#64748b;">Chưa ĐK</span>'
                btn_lbl = "Chọn lớp"
                btn_cls = "btn btn-sm btn-primary"
            hl = ' style="background:#eff6ff;"' if cc == sel_cc else ""
            course_rows += f"""
            <tr{hl}>
              <td><strong>{_esc(cc)}</strong></td>
              <td>{_esc(c_name)}</td>
              <td style="text-align:center;">{c_credits} TC</td>
              <td style="text-align:center;">{st_html}</td>
              <td style="text-align:center;">
                <a href="/?tab=register&student_id={active_sid}&keyword={quote_plus(keyword)}&course_code={quote_plus(cc)}" class="{btn_cls}" style="text-decoration:none;">{btn_lbl}</a>
              </td>
            </tr>"""

        if not course_rows:
            course_rows = '<tr><td colspan="5" class="empty-state">Không có học phần nào.</td></tr>'

        body_html = f"""
        {detail_panel}
        <div class="portal-panel">
          <div class="portal-panel-header">
            <span>Đăng ký học phần ({len(grouped)} môn)</span>
            <span class="portal-header-sub">Tổng tín chỉ: <strong>{total_credits} / 24 TC</strong></span>
          </div>
          <div class="portal-panel-body">
            <form method="get" action="/" class="filter-bar" style="margin-bottom:12px;">
              <input type="hidden" name="tab" value="register" />
              <input type="hidden" name="student_id" value="{active_sid}" />
              <div class="form-group">
                <label class="form-label" for="keyword">Tìm kiếm (Mã môn, Tên môn, Giảng viên)</label>
                <input id="keyword" name="keyword" type="text" class="form-control" value="{_esc(keyword)}" placeholder="VD: INF04123, Cấu trúc dữ liệu..." />
              </div>
              <button type="submit" class="btn btn-sm btn-primary">Lọc</button>
              <a class="btn btn-sm btn-outline" href="/?tab=register&student_id={active_sid}" style="text-decoration:none;">Đặt lại</a>
            </form>
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th style="width:120px;">Mã môn</th>
                    <th>Tên học phần</th>
                    <th style="width:80px; text-align:center;">Tín chỉ</th>
                    <th style="width:180px; text-align:center;">Trạng thái</th>
                    <th style="width:110px; text-align:center;">Thao tác</th>
                  </tr>
                </thead>
                <tbody>{course_rows}</tbody>
              </table>
            </div>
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
            body_html = render_report_panel(conn, class_id, active_sid, request.query_params.get("q", ""))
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
      <div class="topbar-left"><span class="portal-badge">Hệ: Đại học (Tín chỉ) &nbsp; NH: {_esc(cur_nh)} &nbsp; HK: {_esc(cur_hk)}</span></div>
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

    sid = _student_scope(conn, user)
    if not sid:
        return RedirectResponse("/?tab=profile&err=" + quote_plus("Tài khoản chưa được liên kết hồ sơ. Vui lòng liên hệ admin."), status_code=303)

    # Không cập nhật student_code: mã số do admin cấp
    conn.execute(
        "UPDATE students SET full_name=?, email=?, class_group=?, major=?, academic_year=?, profile_json=? WHERE id=?",
        (name, mail, cls, maj, acad_year, prof_str, sid),
    )
    conn.execute("UPDATE users SET full_name = ? WHERE id = ?", (name, user["sub"]))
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


@router.post("/web/switch-section")
def web_switch_section(
    student_id: int = Form(...),
    old_section_id: int = Form(...),
    new_section_id: int = Form(...),
    course_code: str = Form(""),
    dkmh_token: Optional[str] = Cookie(default=None),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    user = _current_user(dkmh_token)
    if not user:
        return RedirectResponse("/?auth=login", status_code=303)
    if str(user.get("role", "")).upper() == "STUDENT":
        own_id = _student_scope(conn, user)
        if own_id != student_id:
            return RedirectResponse(f"/?tab=register&student_id={own_id}&err=" + quote_plus("Không có quyền thao tác sinh viên khác."), status_code=303)

    cc_q = f"&course_code={quote_plus(course_code)}" if course_code else ""
    try:
        EnrollmentCancellationService(conn).cancel_enrollment(student_id, old_section_id)
    except Exception as exc:
        return RedirectResponse(f"/?tab=register&student_id={student_id}{cc_q}&err=" + quote_plus(str(exc)), status_code=303)

    try:
        RegistrationService(conn).register_course(student_id, new_section_id)
        return RedirectResponse(f"/?tab=register&student_id={student_id}{cc_q}&msg=" + quote_plus("Đã đổi lớp học phần thành công."), status_code=303)
    except Exception as exc:
        try:
            RegistrationService(conn).register_course(student_id, old_section_id)
        except Exception:
            pass
        return RedirectResponse(f"/?tab=register&student_id={student_id}{cc_q}&err=" + quote_plus("Không thể đổi sang lớp mới (đã giữ nguyên lớp cũ): " + str(exc)), status_code=303)


@router.get("/web/student/results")
def web_student_results(request: Request, student_id: int = 0,
                        conn: sqlite3.Connection = Depends(_get_db_from_app)):
    import json, re
    from html import escape
    from fastapi.responses import HTMLResponse

    user = _current_user(request.cookies.get(AUTH_COOKIE_NAME))
    if not user:
        return RedirectResponse("/?auth=login", status_code=303)
    sid = student_id if str(user.get("role", "")).upper() == "ADMIN" else _student_scope(conn, user)

    for ddl in (
        "grade_sheets (section_id INTEGER, student_id INTEGER, cc REAL, gk REAL, ck REAL, total REAL, PRIMARY KEY (section_id, student_id))",
        "grade_raw (section_id INTEGER, student_id INTEGER, data TEXT, PRIMARY KEY (section_id, student_id))",
        "grade_locks (section_id INTEGER PRIMARY KEY, locked_by TEXT, locked_at TEXT DEFAULT CURRENT_TIMESTAMP)",
    ):
        conn.execute("CREATE TABLE IF NOT EXISTS " + ddl)

    rows = conn.execute(
        """SELECT cs.semester, c.course_code, c.course_name, c.credits, cs.section_code, g.total, r.data, l.section_id
           FROM enrollments e
           JOIN class_sections cs ON cs.id = e.section_id
           JOIN courses c ON c.id = cs.course_id
           LEFT JOIN grade_sheets g ON g.section_id = cs.id AND g.student_id = e.student_id
           LEFT JOIN grade_raw r ON r.section_id = cs.id AND r.student_id = e.student_id
           LEFT JOIN grade_locks l ON l.section_id = cs.id
           WHERE e.student_id = ? AND e.status IN ('ENROLLED', 'REGISTERED', 'COMPLETED')
           ORDER BY cs.semester, c.course_code""",
        (sid,),
    ).fetchall()
    who = conn.execute("SELECT full_name, student_code FROM students WHERE id = ?", (sid,)).fetchone()
    who = f"{escape(str(who[0]))} ({escape(str(who[1]))}) - Sinh viên" if who else ""

    def grade(t):
        for low, letter, four in ((8.5, "A", 4.0), (7, "B", 3.0), (5.5, "C", 2.0), (4, "D", 1.0)):
            if t >= low:
                return letter, four
        return "F", 0.0

    def average(items):
        credits = sum(c for c, _ in items)
        if not credits:
            return "", ""
        return (f"{sum(c * t for c, t in items) / credits:.2f}",
                f"{sum(c * grade(t)[1] for c, t in items) / credits:.2f}")

    def title(sem):
        m = re.fullmatch(r"(\d{4})-(\d)", sem)
        return f"Học kỳ: {m[2]} - năm học: {m[1]} - {int(m[1]) + 1}" if m else "Học kỳ: " + escape(sem)

    names = ["Chuyên cần", "Kiểm tra 1", "Kiểm tra 2", "Kiểm tra 3", "Bài tập lớn", "Thực hành", "Điểm thi"]
    heads = "".join(f"<th>{h}</th>" for h in ("Stt", "Mã HP", "Tên học phần", "Nhóm", "Tín chỉ", "Thang điểm 10", "Thang điểm 4", "Thang điểm chữ", "Chi tiết"))
    blocks, dialogs, best, n = "", "", {}, 0
    for sem in dict.fromkeys(str(r[0]) for r in rows):
        body, term, credits_all = "", [], 0
        for i, r in enumerate((x for x in rows if str(x[0]) == sem), 1):
            n += 1
            _, code, name, credits, section, total, data, lock = tuple(r)
            credits_all += credits
            letter, four = grade(total) if total is not None else ("", "")
            if total is not None and lock is not None:
                term.append((credits, total))
                best[code] = (credits, max(total, best.get(code, (0, 0))[1]))
            score = "" if total is None else f"{total:.1f}" + ("" if lock is not None else " *")
            point = "" if total is None else f"{four:.2f}"
            body += (f"<tr><td>{i}</td><td>{escape(code)}</td><td class='l'>{escape(name)}</td>"
                     f"<td>{escape(section.rsplit('-', 1)[-1])}</td><td>{credits}</td><td>{score}</td><td>{point}</td><td>{letter}</td>"
                     f"<td><button class='info' onclick='d{n}.showModal()'>Xem</button></td></tr>")
            cells = json.loads(data or "[]") or [None] * 7
            lines = "".join(f"<tr><td>{lb}</td><td>{'' if v in (None, '') else escape(str(v))}</td></tr>"
                            for k, (lb, v) in enumerate(zip(names, cells)) if v not in (None, "") or k in (0, 1, 2, 6))
            lines += f"<tr class='b'><td>Thang điểm 10</td><td>{score}</td></tr><tr class='b'><td>Thang điểm 4</td><td>{point}</td></tr>"
            dialogs += (f"<dialog id='d{n}'><header>Chi tiết điểm: {escape(name)}<button onclick='d{n}.close()'>Đóng</button></header>"
                        f"<table>{lines}</table></dialog>")

        t10, t4 = average(term)
        c10, c4 = average(list(best.values()))
        earned = sum(c for c, t in best.values() if t >= 4) if best else ""
        summary = "".join(f"<div><span>{a}</span><b>{b}</b></div>" for a, b in (
            ("Tổng số tín chỉ học kỳ", credits_all), ("Số tín chỉ tích lũy", earned),
            ("Điểm trung bình học kỳ hệ 10", t10), ("Điểm trung bình học kỳ hệ 4", t4),
            ("Điểm trung bình tích lũy hệ 10", c10), ("Điểm trung bình tích lũy hệ 4", c4)))
        blocks += (f"<section><h2>{title(sem)}</h2><div class='wrap'><table class='list'><tr>{heads}</tr>{body}</table></div>"
                   f"<div class='sum'>{summary}</div></section>")

    css = """
    body{margin:0;background:#f4f6f9;color:#1e293b;font:14px/1.5 'Segoe UI',sans-serif}
    .bar{background:#1c578f;color:#fff;font-weight:600;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;padding:10px max(16px,calc(50% - 600px))}
    nav{background:#fff;border-bottom:1px solid #dbe3ee;padding:12px max(16px,calc(50% - 600px))}
    nav a{color:#475569;text-decoration:none;font-weight:600}
    main{max-width:1200px;margin:0 auto;padding:4px 16px 24px}
    section{background:#fff;border:1px solid #dbe3ee;border-radius:8px;overflow:hidden;margin-top:18px}
    h2{margin:0;background:#28649f;color:#fff;font-size:15px;padding:10px 16px}
    .wrap{overflow-x:auto} table{width:100%;border-collapse:collapse}
    th,td{border:1px solid #dbe3ee;padding:7px 10px;text-align:center} th{background:#eef3f8}
    td.l{text-align:left} .list tr:nth-child(odd) td{background:#fafbfd}
    button{cursor:pointer;border:0;border-radius:4px;background:#1c578f;color:#fff;padding:4px 12px}
    .sum{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:6px 48px;padding:14px 16px}
    .sum div{display:flex;justify-content:space-between}
    dialog{width:min(640px,92vw);padding:0;border:1px solid #28649f;border-radius:8px}
    dialog::backdrop{background:rgba(15,35,60,.5)}
    header{display:flex;justify-content:space-between;align-items:center;gap:12px;background:#28649f;color:#fff;padding:10px 14px;font-weight:600}
    dialog td:first-child{text-align:right;width:40%;background:#eef3f8} .b{font-weight:700}
    footer{background:#fff;border-top:1px solid #dbe3ee;text-align:center;color:#64748b;padding:16px}
    """
    return HTMLResponse(f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>Kết quả học tập</title>
    <style>{css}</style></head><body>
    <div class="bar"><span>Kết quả học tập sinh viên</span><span>{who}</span></div>
    <nav><a href="/">← Trang thông tin</a></nav>
    <main>{blocks or "<p>Bạn chưa đăng ký môn nào.</p>"}
    <p><i>(*) Điểm tạm thời, chưa khóa. Trung bình và tích lũy chỉ tính điểm đã khóa.</i></p></main>
    <footer>Hệ Thống Quản lý Và Đăng ký Học Phần - Nhóm 15</footer>{dialogs}</body></html>""")
