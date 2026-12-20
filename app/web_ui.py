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
    issue_token,
    verify_token,
)
from src.services.course_service import get_open_sections, search_courses
from src.services.enrollment_service import (
    CancellationError,
    EnrollmentCancellationService,
)
from src.services.registration_service import (
    CapacityExceededError,
    DuplicateCourseError,
    RegistrationService,
    SectionNotFoundError,
    StudentNotFoundError,
)
from src.services.schedule_tuition_service import ScheduleTuitionService

router = APIRouter(tags=["Web UI (Python SSR)"])

AUTH_COOKIE_NAME = "dkmh_token"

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

# ==================== GIAO DIỆN ĐĂNG NHẬP ====================
def _render_auth_page(msg: str = "", err: str = "") -> str:
    notice = ""
    if msg:
        notice = f'<div style="background:#d4edda;color:#155724;padding:10px;margin-bottom:15px;border-radius:4px;font-size:13px;">{_esc(msg)}</div>'
    elif err:
        notice = f'<div style="background:#f8d7da;color:#721c24;padding:10px;margin-bottom:15px;border-radius:4px;font-size:13px;">{_esc(err)}</div>'

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Trường Đại học Sư phạm, Đại học Huế - Cổng Đăng Ký Học Phần</title>
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" />
  <style>
    body {{ font-family: Arial, sans-serif; background: #eef2f7; margin: 0; padding: 0; display: flex; flex-direction: column; min-height: 100vh; justify-content: space-between; }}
    header {{ background: #003366; color: white; padding: 15px 30px; display: flex; align-items: center; gap: 15px; border-bottom: 3px solid #b22222; }}
    header img {{ width: 50px; height: 50px; }}
    header h1 {{ font-size: 18px; margin: 0; font-weight: bold; text-transform: uppercase; }}
    header p {{ font-size: 12px; margin: 3px 0 0 0; color: #d0e1f9; }}
    .main-login {{ display: flex; justify-content: center; align-items: center; padding: 40px 20px; gap: 40px; flex-wrap: wrap; }}
    .login-box {{ background: white; width: 350px; border-radius: 6px; box-shadow: 0 4px 15px rgba(0,0,0,0.1); border: 1px solid #ccc; overflow: hidden; }}
    .login-box-header {{ background: #003366; color: white; padding: 10px 15px; font-size: 14px; font-weight: bold; display: flex; align-items: center; gap: 10px; }}
    .login-form {{ padding: 25px 20px; }}
    .form-group {{ margin-bottom: 15px; position: relative; }}
    .form-group input {{ width: 100%; padding: 10px 10px 10px 35px; border: 1px solid #ccc; border-radius: 4px; box-sizing: border-box; font-size: 13px; }}
    .form-group i {{ position: absolute; left: 10px; top: 12px; color: #666; }}
    .login-btn {{ background: #003366; color: white; border: none; padding: 10px 20px; font-weight: bold; border-radius: 4px; cursor: pointer; float: right; font-size: 13px; }}
    .login-btn:hover {{ background: #002244; }}
    .notice-box {{ background: white; width: 450px; min-height: 200px; border: 1px solid #ccc; border-radius: 6px; padding: 20px; box-shadow: 0 4px 15px rgba(0,0,0,0.05); position: relative; }}
    .notice-title {{ position: absolute; top: -15px; left: 50%; transform: translateX(-50%); background: white; padding: 2px 20px; border: 1px solid #ffcccc; color: #cc0000; font-weight: bold; font-size: 13px; border-radius: 15px; text-transform: uppercase; }}
    footer {{ text-align: center; padding: 15px; font-size: 12px; color: #555; background: #f8f9fa; border-top: 1px solid #ddd; }}
  </style>
</head>
<body>
  <header>
    <div style="background:white; border-radius:50%; padding:5px; display:flex; justify-content:center; align-items:center;">
      <i class="fa-solid fa-graduation-cap" style="font-size:28px; color:#003366;"></i>
    </div>
    <div>
      <h1>TRƯỜNG ĐẠI HỌC SƯ PHẠM, ĐẠI HỌC HUẾ</h1>
      <p>UNIVERSITY OF EDUCATION, HUE UNIVERSITY</p>
    </div>
  </header>

  <div class="main-login">
    <div class="login-box">
      <div class="login-box-header">
        <i class="fa-solid fa-lock" style="color: #ffcc00;"></i> Đăng nhập hệ thống
      </div>
      <form method="post" action="/web/login" class="login-form">
        {notice}
        <div class="form-group">
          <i class="fa-solid fa-user"></i>
          <input type="text" name="username" required placeholder="Mã số đăng nhập..." />
        </div>
        <div class="form-group">
          <i class="fa-solid fa-key" style="color: #ffcc00;"></i>
          <input type="password" name="password" required placeholder="Mật khẩu..." />
        </div>
        <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 15px;">
          <a href="#" style="font-size: 12px; color: #0056b3; text-decoration: none;">Quên mật khẩu</a>
          <button type="submit" class="login-btn">ĐĂNG NHẬP</button>
        </div>
      </form>
    </div>

    <div class="notice-box">
      <div class="notice-title">THÔNG BÁO MỚI NHẤT</div>
      <div style="margin-top: 20px; font-size: 13px; color: #444;">
        <ul>
          <li style="margin-bottom: 10px;">Hướng dẫn đăng ký học phần học kỳ 1 (2026-2027) cho sinh viên toàn trường.</li>
          <li>Lịch nộp học phí trực tuyến và xử lý các trường hợp trùng lịch học, học lại.</li>
        </ul>
      </div>
    </div>
  </div>

  <footer>
   123 ABC, DEF, Tel: 0123456789
  </footer>
</body>
</html>"""

# ==================== ROUTER CHÍNH (DASHBOARD & CÁC TAB) ====================
@router.get("/", response_class=HTMLResponse)
def web_home(
    tab: str = Query("home"),
    student_id: Optional[int] = Query(None),
    keyword: str = Query(""),
    week: int = Query(1, ge=1, le=15),
    msg: str = Query(""),
    err: str = Query(""),
    dkmh_token: Optional[str] = Cookie(default=None),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
) -> HTMLResponse:
    user = _current_user(dkmh_token)
    if not user:
        return HTMLResponse(_render_auth_page(msg=msg, err=err))

    students = [
        dict(r) for r in conn.execute("SELECT id, student_code, full_name, email, major, academic_year FROM students ORDER BY id").fetchall()
    ]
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
        notice_html = f'<div style="background:#d4edda;color:#155724;padding:10px;margin-bottom:15px;border-radius:4px;font-size:13px;">{_esc(msg)}</div>'
    elif err:
        notice_html = f'<div style="background:#f8d7da;color:#721c24;padding:10px;margin-bottom:15px;border-radius:4px;font-size:13px;">{_esc(err)}</div>'

    student_options = "".join(
        f'<option value="{s["id"]}" {"selected" if s["id"] == active_sid else ""}>{_esc(s["full_name"])} ({_esc(s["student_code"])})</option>'
        for s in students
    ) if students else '<option value="">Chưa có sinh viên</option>'

    # ==================== RENDER NỘI DUNG THEO TAB ====================
    body_html = ""
    
    # 1. TRANG CHỦ / DASHBOARD VỚI CÁC ICON MỤC
    if tab == "home":
        body_html = f"""
        <div style="display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 20px; padding: 20px 0;">
          <a href="/?tab=timetable&student_id={active_sid}" style="text-decoration:none; color:inherit; text-align:center; background:white; padding:15px; border-radius:8px; border:1px solid #ddd; box-shadow:0 2px 5px rgba(0,0,0,0.05); display:block;">
            <i class="fa-solid fa-calendar-days" style="font-size:36px; color:#003366; margin-bottom:10px;"></i>
            <div style="font-size:13px; font-weight:bold;">Thời khóa biểu</div>
          </a>
          <a href="/?tab=info&student_id={active_sid}" style="text-decoration:none; color:inherit; text-align:center; background:white; padding:15px; border-radius:8px; border:1px solid #ddd; box-shadow:0 2px 5px rgba(0,0,0,0.05); display:block;">
            <i class="fa-solid fa-user-gear" style="font-size:36px; color:#003366; margin-bottom:10px;"></i>
            <div style="font-size:13px; font-weight:bold;">Thông tin sinh viên</div>
          </a>
          <a href="/?tab=plan&student_id={active_sid}" style="text-decoration:none; color:inherit; text-align:center; background:white; padding:15px; border-radius:8px; border:1px solid #ddd; box-shadow:0 2px 5px rgba(0,0,0,0.05); display:block;">
            <i class="fa-solid fa-book-open" style="font-size:36px; color:#003366; margin-bottom:10px;"></i>
            <div style="font-size:13px; font-weight:bold;">Kế hoạch học tập</div>
          </a>
          <a href="/?tab=register&student_id={active_sid}" style="text-decoration:none; color:inherit; text-align:center; background:white; padding:15px; border-radius:8px; border:1px solid #ddd; box-shadow:0 2px 5px rgba(0,0,0,0.05); display:block;">
            <i class="fa-solid fa-pen-to-square" style="font-size:36px; color:#003366; margin-bottom:10px;"></i>
            <div style="font-size:13px; font-weight:bold;">Đăng ký học phần</div>
          </a>
          <a href="/?tab=tuition&student_id={active_sid}" style="text-decoration:none; color:inherit; text-align:center; background:white; padding:15px; border-radius:8px; border:1px solid #ddd; box-shadow:0 2px 5px rgba(0,0,0,0.05); display:block;">
            <i class="fa-solid fa-file-invoice-dollar" style="font-size:36px; color:#003366; margin-bottom:10px;"></i>
            <div style="font-size:13px; font-weight:bold;">Học phí</div>
          </a>
        </div>
        """

    # 2. THÔNG TIN SINH VIÊN
    elif tab == "info":
        sv = active_student or {}
        body_html = f"""
        <div style="background:white; padding:20px; border-radius:6px; border:1px solid #ddd;">
          <h3 style="color:#003366; border-bottom:2px solid #003366; padding-bottom:8px; margin-top:0;">Lý lịch sinh viên</h3>
          <table style="width:100%; font-size:13px; border-collapse:collapse;">
            <tr><td style="padding:8px; font-weight:bold; width:200px;">Mã sinh viên:</td><td>{_esc(sv.get('student_code'))}</td><td style="font-weight:bold;">Họ và tên:</td><td>{_esc(sv.get('full_name'))}</td></tr>
            <tr><td style="padding:8px; font-weight:bold;">Ngành / Khoa:</td><td>{_esc(sv.get('major'))}</td><td style="font-weight:bold;">Email:</td><td>{_esc(sv.get('email'))}</td></tr>
            <tr><td style="padding:8px; font-weight:bold;">Khóa học:</td><td>{_esc(sv.get('academic_year'))}</td><td style="font-weight:bold;">Tín chỉ đã ĐK:</td><td>{total_credits} / 24 TC</td></tr>
          </table>
        </div>
        """

    # 3. ĐĂNG KÝ HỌC PHẦN & HỦY MÔN HỌC (US5)
    elif tab == "register":
        sections = get_open_sections(db=conn, semester="2026-1")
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
                    f'<button type="submit" style="background:#dc3545; color:white; border:none; padding:5px 10px; border-radius:3px; cursor:pointer;">Hủy ĐK</button></form>'
                )
            else:
                disabled = "disabled" if (is_full or not active_student) else ""
                btn_text = "Hết chỗ" if is_full else "Đăng ký"
                action_btn = (
                    f'<form method="post" action="/web/enroll" style="margin:0;">'
                    f'<input type="hidden" name="student_id" value="{active_sid}" />'
                    f'<input type="hidden" name="section_id" value="{sid}" />'
                    f'<button type="submit" style="background:#003366; color:white; border:none; padding:5px 10px; border-radius:3px; cursor:pointer;" {disabled}>{btn_text}</button></form>'
                )
            section_rows += f"""
            <tr style="border-bottom: 1px solid #eee;">
              <td style="padding:8px;"><code>{_esc(sec['section_code'])}</code></td>
              <td style="padding:8px;"><strong>{_esc(sec['course_code'])}</strong> - {_esc(sec['course_name'])}</td>
              <td style="padding:8px;">{_esc(sec['credits'])} TC</td>
              <td style="padding:8px;">{_esc(sec['lecturer'])}</td>
              <td style="padding:8px;">{_esc(sec['schedule'])}</td>
              <td style="padding:8px;">{sec['enrolled_count']}/{sec['max_capacity']}</td>
              <td style="padding:8px; text-align:center;">{action_btn}</td>
            </tr>"""

        body_html = f"""
        <div style="background:white; padding:20px; border-radius:6px; border:1px solid #ddd;">
          <div style="display:flex; justify-content:space-between; margin-bottom:15px; align-items:center;">
            <h3 style="margin:0; color:#003366;">Đăng ký học phần (Đã ĐK: {total_credits}/24 TC)</h3>
          </div>
          <form method="get" action="/" style="margin-bottom:15px; display:flex; gap:10px;">
            <input type="hidden" name="tab" value="register" />
            <input type="hidden" name="student_id" value="{active_sid}" />
            <input type="text" name="keyword" value="{_esc(keyword)}" placeholder="Nhập mã môn hoặc tên môn..." style="padding:6px; width:300px; border:1px solid #ccc; border-radius:4px;" />
            <button type="submit" style="background:#003366; color:white; border:none; padding:6px 15px; border-radius:4px; cursor:pointer;">Tìm kiếm</button>
          </form>
          <table style="width:100%; border-collapse:collapse; font-size:13px;">
            <thead>
              <tr style="background:#003366; color:white; text-align:left;">
                <th style="padding:8px;">Mã lớp</th><th style="padding:8px;">Tên môn học</th><th style="padding:8px;">TC</th><th style="padding:8px;">Giảng viên</th><th style="padding:8px;">Lịch học</th><th style="padding:8px;">Sĩ số</th><th style="padding:8px; text-align:center;">Thao tác</th>
              </tr>
            </thead>
            <tbody>{section_rows}</tbody>
          </table>
        </div>
        """

    # 4. THỜI KHÓA BIỂU & HỌC PHÍ (US6)
    elif tab == "timetable":
        item_rows = "".join(
            f'<tr style="border-bottom:1px solid #eee;"><td style="padding:8px;">{_esc(it.course_code)}</td><td style="padding:8px;">{_esc(it.course_name)}</td><td style="padding:8px;">{it.credits}</td><td style="padding:8px;">{_esc(it.room)}</td><td style="padding:8px;">{_esc(it.lecturer)}</td><td style="padding:8px;">Tiết {it.start_period}-{it.end_period}</td></tr>'
            for it in items
        ) or '<tr><td colspan="6" style="text-align:center; padding:20px; color:#777;">Chưa có học phần nào được đăng ký.</td></tr>'

        body_html = f"""
        <div style="background:white; padding:20px; border-radius:6px; border:1px solid #ddd;">
          <h3 style="color:#003366; margin-top:0;">Thời khóa biểu sinh viên (HK1 - 2026-2027)</h3>
          <p style="font-size:13px;">Tổng số môn: <b>{total_courses}</b> | Tổng tín chỉ: <b>{total_credits}</b> | Học phí tạm tính: <span style="color:red; font-weight:bold;">{est_tuition:,} đ</span></p>
          <table style="width:100%; border-collapse:collapse; font-size:13px; margin-top:15px;">
            <thead>
              <tr style="background:#003366; color:white; text-align:left;">
                <th style="padding:8px;">Mã môn</th><th style="padding:8px;">Tên môn học</th><th style="padding:8px;">TC</th><th style="padding:8px;">Phòng</th><th style="padding:8px;">Giảng viên</th><th style="padding:8px;">Tiết học</th>
              </tr>
            </thead>
            <tbody>{item_rows}</tbody>
          </table>
        </div>
        """
    
    elif tab == "plan":
        body_html = '<div style="background:white; padding:20px; border-radius:6px; border:1px solid #ddd;"><h3>Kế hoạch học tập toàn khóa</h3><p>Chương trình đào tạo ngành Sư phạm Tin học theo hệ thống tín chỉ.</p></div>'
    
    elif tab == "tuition":
        body_html = f'<div style="background:white; padding:20px; border-radius:6px; border:1px solid #ddd;"><h3>Thông tin học phí</h3><p>Tổng học phí tạm tính dựa trên số tín chỉ đã đăng ký ({total_credits} TC): <b style="color:red;">{est_tuition:,} VNĐ</b></p></div>'

    return HTMLResponse(f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Cổng Thông Tin Đào Tạo - DKMH</title>
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" />
  <style>
    body {{ font-family: Arial, sans-serif; background: #eef2f7; margin: 0; padding: 0; display: flex; flex-direction: column; min-height: 100vh; justify-content: space-between; }}
    header {{ background: #003366; color: white; padding: 12px 25px; display: flex; align-items: center; justify-content: space-between; border-bottom: 3px solid #b22222; }}
    .topbar {{ background: #f8f9fa; padding: 8px 25px; border-bottom: 1px solid #ddd; display: flex; justify-content: space-between; align-items: center; font-size: 13px; }}
    .container {{ max-width: 1100px; margin: 20px auto; width: 100%; box-sizing: border-box; padding: 0 15px; flex-grow: 1; }}
    footer {{ text-align: center; padding: 15px; font-size: 12px; color: #555; background: #f8f9fa; border-top: 1px solid #ddd; }}
  </style>
</head>
<body>
  <div>
    <header>
      <div style="display:flex; align-items:center; gap:15px;">
        <i class="fa-solid fa-graduation-cap" style="font-size:28px;"></i>
        <div>
          <h1 style="font-size:16px; margin:0; font-weight:bold;">TRƯỜNG ĐẠI HỌC SƯ PHẠM, ĐẠI HỌC HUẾ</h1>
          <p style="font-size:11px; margin:2px 0 0 0; color:#d0e1f9;">UNIVERSITY OF EDUCATION, HUE UNIVERSITY</p>
        </div>
      </div>
      <div>
        <span style="font-size:13px;">Tài khoản: <b>{_esc(user.get('username'))}</b></span>
      </div>
    </header>

    <div class="topbar">
      <div><b>Hệ: Đại học (Tín chỉ)</b> &bull; NH: 2026-2027 &bull; HK: 1</div>
      <div style="display:flex; align-items:center; gap:15px;">
        <a href="/?tab=home" style="text-decoration:none; color:#003366; font-weight:bold;"><i class="fa-solid fa-house"></i> Trang chủ</a>
        <form method="get" action="/" style="margin:0; display:inline;">
          <input type="hidden" name="tab" value="{_esc(tab)}" />
          <select name="student_id" onchange="this.form.submit()" style="padding:3px; font-size:12px;">{student_options}</select>
        </form>
        <form method="post" action="/web/logout" style="margin:0; display:inline;">
          <button type="submit" style="background:none; border:none; color:#cc0000; cursor:pointer; font-size:13px; font-weight:bold;"><i class="fa-solid fa-right-from-bracket"></i> Đăng xuất</button>
        </form>
      </div>
    </div>

    <div class="container">
      {notice_html}
      {body_html}
    </div>
  </div>

  <footer>
    Hệ thống Quản lý Đăng ký Học phần &mdash; Nhóm 15 (Software Engineering)
  </footer>
</body>
</html>""")

@router.post("/web/login")
def web_login(username: str = Form(...), password: str = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    try:
        user = AuthService(conn).authenticate_user(username, password)
        token = issue_token(user)
    except (InvalidCredentialsError, AccountLockedError) as exc:
        return RedirectResponse(f"/?err={quote_plus(str(exc))}", status_code=303)
    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(AUTH_COOKIE_NAME, token, httponly=True, samesite="lax")
    return resp

@router.post("/web/logout")
def web_logout():
    resp = RedirectResponse("/?msg=" + quote_plus("Đã đăng xuất thành công."), status_code=303)
    resp.delete_cookie(AUTH_COOKIE_NAME)
    return resp

@router.post("/web/enroll")
def web_enroll(student_id: int = Form(...), section_id: int = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    try:
        RegistrationService(conn).register_course(student_id, section_id)
        return RedirectResponse(f"/?tab=register&student_id={student_id}&msg=" + quote_plus("Đăng ký học phần thành công."), status_code=303)
    except (CapacityExceededError, DuplicateCourseError, StudentNotFoundError, SectionNotFoundError) as exc:
        return RedirectResponse(f"/?tab=register&student_id={student_id}&err=" + quote_plus(str(exc)), status_code=303)

@router.post("/web/cancel")
def web_cancel(student_id: int = Form(...), section_id: int = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    try:
        res = EnrollmentCancellationService(conn).cancel_enrollment(student_id, section_id)
        return RedirectResponse(f"/?tab=register&student_id={student_id}&msg=" + quote_plus(res.message), status_code=303)
    except CancellationError as exc:
        return RedirectResponse(f"/?tab=register&student_id={student_id}&err=" + quote_plus(str(exc)), status_code=303)