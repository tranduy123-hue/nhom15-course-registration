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
    if tab == "info":
        sv_code = active_student["student_code"] if active_student else "---"
        sv_name = active_student["full_name"] if active_student else "---"
        sv_major = active_student["major"] if active_student else "---"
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
        <div class="portal-panel">
          <div class="portal-panel-header">
            <span>Thông tin sinh viên hiện tại</span>
            <a class="btn btn-sm btn-outline" href="/?tab=register&student_id={active_sid}" style="text-decoration:none;">Đăng ký học phần &rarr;</a>
          </div>
          <div class="portal-panel-body">
            <div class="student-card-grid">
              <div class="mini-stat"><div class="mini-stat-label">Mã sinh viên</div><div class="mini-stat-value">{_esc(sv_code)}</div></div>
              <div class="mini-stat"><div class="mini-stat-label">Họ và tên</div><div class="mini-stat-value">{_esc(sv_name)}</div></div>
              <div class="mini-stat"><div class="mini-stat-label">Ngành / Khoa</div><div class="mini-stat-value">{_esc(sv_major)}</div></div>
              <div class="mini-stat"><div class="mini-stat-label">Tín chỉ đã ĐK</div><div class="mini-stat-value">{total_credits} / 24 TC</div></div>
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

    return HTMLResponse(f"""<!DOCTYPE html>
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
        <span style="font-size:12.5px;">{_esc(user.get('username'))} ({_esc(user.get('role'))})</span>
        <form method="post" action="/web/logout" style="margin:0;">
          <button type="submit" class="topbar-reset-btn">Đăng xuất</button>
        </form>
      </div>
    </div>
  </header>
  <nav class="portal-subnav">
    <div class="subnav-inner">
      <div class="nav-tabs">
        <a href="/?tab=info&student_id={active_sid}" class="nav-tab {'active' if tab == 'info' else ''}" style="text-decoration:none;">Thông tin đăng ký môn học</a>
        <a href="/?tab=register&student_id={active_sid}" class="nav-tab {'active' if tab == 'register' else ''}" style="text-decoration:none;">Đăng ký học phần</a>
        <a href="/?tab=timetable&student_id={active_sid}&week={week}" class="nav-tab {'active' if tab == 'timetable' else ''}" style="text-decoration:none;">Thời khóa biểu</a>
        {report_nav}
        {admin_nav}
      </div>
      <div class="nav-credit-status">
        <span class="status-pill">Đã ĐK: {total_courses} môn &bull; {total_credits} / 24 tín chỉ</span>
      </div>
    </div>
  </nav>
  <main class="main-container">
    {notice_html}
    {body_html}
  </main>
  <footer class="portal-footer"><span> Hệ Thống Quản lý Và Đăng ký Học Phần - Nhóm 15 </span></footer>
</body>
</html>""", status_code=page_status, headers=page_headers)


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
    resp.set_cookie(AUTH_COOKIE_NAME, token, httponly=True, samesite="lax")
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
    resp.set_cookie(AUTH_COOKIE_NAME, token, httponly=True, samesite="lax")
    return resp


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
