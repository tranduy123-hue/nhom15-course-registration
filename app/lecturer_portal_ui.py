"""Giao diện & routes riêng cho Cổng Giảng viên (Lecturer Portal - port 8004)."""

import sqlite3
from typing import Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, Cookie, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from src.services.auth_service import AuthService, issue_token, verify_token
from .web_ui import (
    _current_user,
    _esc,
    _get_db_from_app,
    _render_auth_page,
)

LECTURER_COOKIE_NAME = "dkmh_lecturer_token"
router = APIRouter()


def _require_lecturer_cookie(request: Request) -> Optional[dict]:
    tok = request.cookies.get(LECTURER_COOKIE_NAME)
    if not tok:
        return None
    try:
        u = verify_token(tok)
        return u if str(u.get("role", "")).upper() in ("LECTURER", "ADMIN") else None
    except Exception:
        return None


def _grade_to_letter_and_4(g10: Optional[float]) -> tuple[str, str]:
    if g10 is None:
        return ("", "-")
    if g10 >= 8.5:
        return ("4.00", "A")
    if g10 >= 7.0:
        return ("3.00", "B")
    if g10 >= 5.5:
        return ("2.00", "C")
    if g10 >= 4.0:
        return ("1.00", "D")
    return ("0.00", "F")


def _render_lecturer_shell(user: dict, tab: str, body_html: str, msg: str = "", err: str = "") -> HTMLResponse:
    notice_html = ""
    if msg:
        notice_html = f'<div class="toast success" style="position:static;margin-bottom:12px;">{_esc(msg)}</div>'
    elif err:
        notice_html = f'<div class="toast error" style="position:static;margin-bottom:12px;">{_esc(err)}</div>'

    nav_item = (
        ""
        if tab in ("info", "dashboard")
        else '<a href="/" class="nav-tab" style="text-decoration:none;">&larr; Trang Giảng viên</a>'
    )
    role_label = "Giảng viên" if str(user.get("role", "")).upper() == "LECTURER" else str(user.get("role", ""))
    display_name = user.get("full_name") or user.get("username")

    return HTMLResponse(f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Cổng Giảng viên - Nhóm 15</title>
  <link rel="stylesheet" href="/css/styles.css" />
</head>
<body>
  <header class="portal-topbar">
    <div class="topbar-inner">
      <div class="topbar-left"><span class="portal-badge">Hệ: Đại học (Tín chỉ) &nbsp; NH: 2026-2027 &nbsp; HK: 1</span></div>
      <div class="topbar-right">
        <span style="font-size:12.5px;">{_esc(display_name)} ({_esc(role_label)})</span>
        <form method="post" action="/web/logout" style="margin:0;">
          <button type="submit" class="topbar-reset-btn">Đăng xuất</button>
        </form>
      </div>
    </div>
  </header>
  <nav class="portal-subnav">
    <div class="subnav-inner">
      <div class="nav-tabs">{nav_item}</div>
    </div>
  </nav>
  <main class="main-container">
    {notice_html}
    {body_html}
  </main>
  <footer class="portal-footer"><span>Cổng Giảng viên - Hệ thống ĐKMH Nhóm 15</span></footer>
</body>
</html>""")


def _get_lecturer_sections(conn: sqlite3.Connection, user: dict, show_all: bool = False):
    base_sql = """
        SELECT cs.id, cs.section_code, cs.course_id, cs.semester, cs.max_capacity,
               cs.enrolled_count, cs.schedule, cs.room, cs.lecturer, cs.status,
               c.course_code, c.course_name, c.credits
        FROM class_sections cs
        JOIN courses c ON cs.course_id = c.id
    """
    if str(user.get("role", "")).upper() == "ADMIN":
        return conn.execute(base_sql + " ORDER BY c.course_code ASC, cs.section_code ASC").fetchall()

    row = conn.execute("SELECT full_name FROM users WHERE id = ?", (user.get("sub"),)).fetchone()
    name = str(row[0] or "").strip() if row else ""
    return conn.execute(
        base_sql + " WHERE TRIM(cs.lecturer) = ? ORDER BY c.course_code ASC, cs.section_code ASC",
        (name,),
    ).fetchall()


@router.get("/", response_class=HTMLResponse)
def lecturer_home(
    request: Request,
    tab: str = Query("info"),
    section_id: Optional[int] = Query(None),
    show_all: int = Query(0),
    msg: str = Query(""),
    err: str = Query(""),
    dkmh_lecturer_token: Optional[str] = Cookie(default=None),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
) -> HTMLResponse:
    user = _current_user(dkmh_lecturer_token)
    if not user:
        return HTMLResponse(_render_auth_page(msg=msg, err=err))

    if str(user.get("role", "")).upper() not in ("LECTURER", "ADMIN"):
        return _render_lecturer_shell(
            user, tab,
            '<div class="portal-panel"><div class="portal-panel-body" style="color:#b91c1c;">Tài khoản này không có quyền truy cập Cổng Giảng viên.</div></div>',
        )

    if tab == "grades":
        return RedirectResponse(f"/web/lecturer/excel?section_id={section_id or 0}", status_code=303)

    sections = _get_lecturer_sections(conn, user, show_all=bool(show_all))

    if tab == "profile":
        acc = conn.execute("SELECT username, full_name FROM users WHERE id = ?", (user.get("sub"),)).fetchone()
        uname = str(acc[0]) if acc else ""
        try:
            info = conn.execute(
                "SELECT lecturer_code, full_name, email, phone, department FROM lecturers WHERE LOWER(lecturer_code) = LOWER(?)",
                (uname,),
            ).fetchone()
        except sqlite3.OperationalError:
            info = None
        values = list(info) if info else [uname.upper(), acc[1] if acc else "", "", "", ""]
        values.append(", ".join(r["section_code"] for r in sections))
        labels = ["Mã giảng viên", "Họ và tên", "Email", "Số điện thoại", "Khoa / Bộ môn", "Lớp phụ trách"]
        trs = "".join(
            f'<tr><td style="width:220px; padding:10px 16px; border:1px solid #e2e8f0; background:#f8fafc; font-weight:600;">{label}</td>'
            f'<td style="padding:10px 16px; border:1px solid #e2e8f0;">{_esc(str(value or "---"))}</td></tr>'
            for label, value in zip(labels, values)
        )
        note = "" if info else '<p style="padding:10px 16px; color:#b91c1c;">Chưa có hồ sơ trong danh sách giảng viên. Vui lòng liên hệ admin.</p>'
        body_html = f"""
        <div class="portal-panel">
          <div class="portal-panel-header">Thông tin giảng viên</div>
          <div class="portal-panel-body" style="padding:0;">
            <table style="width:100%; border-collapse:collapse;">{trs}</table>{note}
          </div>
        </div>"""
        return _render_lecturer_shell(user, tab, body_html, msg=msg, err=err)

    # --- 1. LỚP GIẢNG DẠY ---
    if tab == "classes":
        sec_trs = ""
        for idx, s in enumerate(sections, 1):
            sec_trs += f"""
            <tr>
              <td style="text-align:center;">{idx}</td>
              <td><code>{_esc(s['section_code'])}</code></td>
              <td><strong>{_esc(s['course_code'])}</strong> - {_esc(s['course_name'])}</td>
              <td style="text-align:center;">{s['credits']}</td>
              <td>{_esc(s['schedule'] or '---')}</td>
              <td style="text-align:center;">{_esc(s['room'] or '---')}</td>
              <td>{_esc(s['lecturer'] or '---')}</td>
              <td style="text-align:center;">{s['enrolled_count']}/{s['max_capacity']}</td>
              <td style="text-align:center;">
                <a class="btn btn-sm btn-primary" href="/?tab=grades&section_id={s['id']}" style="text-decoration:none;">Nhập điểm</a>
              </td>
            </tr>"""
        if not sec_trs:
            sec_trs = '<tr><td colspan="9" class="empty-state">Chưa có lớp học phần nào.</td></tr>'

        body_html = f"""
        <div class="portal-panel">
          <div class="portal-panel-header">Danh sách lớp học phần ({len(sections)} lớp)</div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead>
                <tr>
                  <th style="width:45px; text-align:center;">Stt</th>
                  <th style="width:110px;">Mã lớp</th>
                  <th>Học phần</th>
                  <th style="width:60px; text-align:center;">TC</th>
                  <th>Lịch học</th>
                  <th style="width:80px; text-align:center;">Phòng</th>
                  <th>Giảng viên</th>
                  <th style="width:80px; text-align:center;">Sĩ số</th>
                  <th style="width:110px; text-align:center;">Thao tác</th>
                </tr>
              </thead>
              <tbody>{sec_trs}</tbody>
            </table>
          </div>
        </div>"""
        return _render_lecturer_shell(user, tab, body_html, msg=msg, err=err)

    # --- 2. NHẬP ĐIỂM (A/B/C/D/F) ---
    if tab == "grades":
        if not sections:
            return _render_lecturer_shell(
                user, tab,
                '<div class="portal-panel"><div class="portal-panel-body empty-state">Chưa có lớp học phần nào để nhập điểm.</div></div>',
                msg=msg, err=err,
            )
        active_sec = next((s for s in sections if s["id"] == section_id), sections[0])
        sec_opts = "".join(
            f'<option value="{s["id"]}" {"selected" if s["id"] == active_sec["id"] else ""}>'
            f'{_esc(s["section_code"])} — {_esc(s["course_name"])} ({s["enrolled_count"]} SV)</option>'
            for s in sections
        )

        ar_cols = {r[1] for r in conn.execute("PRAGMA table_info(academic_records)")}
        sem_expr = "ar.semester" if "semester" in ar_cols else "''"
        students = conn.execute(
            f"""
            SELECT s.id AS student_id, s.student_code, s.full_name, s.class_group,
                   ar.grade AS grade, ar.passed AS passed, {sem_expr} AS sem
            FROM enrollments e
            JOIN students s ON e.student_id = s.id
            LEFT JOIN academic_records ar
                ON ar.student_id = s.id AND ar.course_id = ?
            WHERE e.section_id = ? AND e.status IN ('ENROLLED', 'REGISTERED')
            ORDER BY s.student_code ASC
            """,
            (active_sec["course_id"], active_sec["id"]),
        ).fetchall()

        st_trs = ""
        for idx, st in enumerate(students, 1):
            g10 = float(st["grade"]) if st["grade"] is not None else None
            g4, letter = _grade_to_letter_and_4(g10)
            g_val = f"{g10:.1f}" if g10 is not None else ""
            st_trs += f"""
            <tr>
              <td style="text-align:center;">{idx}</td>
              <td><strong>{_esc(st['student_code'])}</strong></td>
              <td>{_esc(st['full_name'])}</td>
              <td style="text-align:center;">{_esc(st['class_group'] or '---')}</td>
              <td style="text-align:center;">
                <input type="number" step="0.1" min="0" max="10" name="grade_{st['student_id']}" value="{g_val}" placeholder="0.0 - 10.0" style="width:95px; padding:5px 8px; border:1px solid #cbd5e1; border-radius:4px; text-align:center;" />
              </td>
              <td style="text-align:center;">{g4}</td>
              <td style="text-align:center;"><strong>{letter}</strong></td>
            </tr>"""
        if not st_trs:
            st_trs = '<tr><td colspan="7" class="empty-state">Lớp học phần này chưa có sinh viên đăng ký.</td></tr>'

        save_btn = (
            '<div style="padding:12px 16px; display:flex; justify-content:space-between; align-items:center; background:#f8fafc; border-top:1px solid #e2e8f0;">'
            '<span style="font-size:12.5px; color:#475569;">Thang điểm: A (8.5–10) &bull; B (7.0–&lt;8.5) &bull; C (5.5–&lt;7.0) &bull; D (4.0–&lt;5.5) &bull; F (&lt;4.0)</span>'
            '<button type="submit" class="btn btn-sm btn-primary" style="padding:8px 18px;">Lưu bảng điểm</button>'
            '</div>'
            if students else ""
        )

        body_html = f"""
        <div class="portal-panel" style="margin-bottom:14px;">
          <div class="portal-panel-header">Chọn lớp học phần để nhập điểm</div>
          <div class="portal-panel-body">
            <form method="get" action="/" style="display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin:0;">
              <input type="hidden" name="tab" value="grades" />
              <select name="section_id" style="min-width:300px; padding:6px 10px; border:1px solid #cbd5e1; border-radius:4px;">{sec_opts}</select>
              <button type="submit" class="btn btn-sm btn-primary">Mở bảng điểm</button>
            </form>
          </div>
        </div>
        <div class="portal-panel">
          <div class="portal-panel-header">Bảng điểm lớp {_esc(active_sec['section_code'])} — {_esc(active_sec['course_name'])} ({len(students)} SV)</div>
          <div class="portal-panel-body" style="padding:0;">
            <form method="post" action="/web/lecturer/grades/save" style="margin:0;">
              <input type="hidden" name="section_id" value="{active_sec['id']}" />
              <input type="hidden" name="course_id" value="{active_sec['course_id']}" />
              <input type="hidden" name="semester" value="{_esc(active_sec['semester'])}" />
              <table class="data-table" style="width:100%; border-collapse:collapse;">
                <thead>
                  <tr>
                    <th style="width:45px; text-align:center;">Stt</th>
                    <th style="width:130px;">Mã SV</th>
                    <th>Họ và tên</th>
                    <th style="width:140px; text-align:center;">Lớp</th>
                    <th style="width:130px; text-align:center;">Điểm hệ 10</th>
                    <th style="width:90px; text-align:center;">Hệ 4</th>
                    <th style="width:90px; text-align:center;">Điểm chữ</th>
                  </tr>
                </thead>
                <tbody>{st_trs}</tbody>
              </table>
              {save_btn}
            </form>
          </div>
        </div>"""
        return _render_lecturer_shell(user, tab, body_html, msg=msg, err=err)

    # --- 3. LỊCH DẠY & LỊCH THI ---
    if tab == "schedule":
        teach_trs = "".join(
            f"""<tr>
              <td style="text-align:center;">{i}</td>
              <td><code>{_esc(s['section_code'])}</code></td>
              <td><strong>{_esc(s['course_code'])}</strong> - {_esc(s['course_name'])}</td>
              <td>{_esc(s['schedule'] or '---')}</td>
              <td style="text-align:center;">{_esc(s['room'] or '---')}</td>
              <td style="text-align:center;">{s['enrolled_count']}/{s['max_capacity']}</td>
            </tr>"""
            for i, s in enumerate(sections, 1)
        ) or '<tr><td colspan="6" class="empty-state">Chưa có lịch giảng dạy.</td></tr>'

        exam_trs = ""
        try:
            course_ids = [s["course_id"] for s in sections]
            if course_ids:
                ph = ",".join("?" for _ in course_ids)
                ex_rows = conn.execute(
                    f"""SELECT es.exam_date, es.exam_shift, es.exam_time, es.exam_room, es.exam_format,
                               c.course_code, c.course_name
                        FROM exam_schedules es
                        JOIN courses c ON es.course_id = c.id
                        WHERE es.course_id IN ({ph})
                        ORDER BY es.exam_date ASC, c.course_code ASC""",
                    course_ids,
                ).fetchall()
                exam_trs = "".join(
                    f"""<tr>
                      <td><strong>{_esc(r['course_code'])}</strong> - {_esc(r['course_name'])}</td>
                      <td style="text-align:center;">{_esc(r['exam_date'])}</td>
                      <td style="text-align:center;">{_esc(r['exam_shift'])}</td>
                      <td style="text-align:center;">{_esc(r['exam_time'])}</td>
                      <td style="text-align:center;">{_esc(r['exam_room'])}</td>
                      <td style="text-align:center;">{_esc(r['exam_format'])}</td>
                    </tr>"""
                    for r in ex_rows
                )
        except Exception:
            exam_trs = ""
        if not exam_trs:
            exam_trs = '<tr><td colspan="6" class="empty-state">Chưa có lịch thi nào được Admin xếp cho các học phần này.</td></tr>'

        body_html = f"""
        <div class="portal-panel" style="margin-bottom:14px;">
          <div class="portal-panel-header">Lịch giảng dạy (HK1 2026-2027)</div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead><tr><th style="width:45px;">Stt</th><th style="width:110px;">Mã lớp</th><th>Học phần</th><th>Lịch học</th><th style="width:90px;">Phòng</th><th style="width:90px;">Sĩ số</th></tr></thead>
              <tbody>{teach_trs}</tbody>
            </table>
          </div>
        </div>
        <div class="portal-panel">
          <div class="portal-panel-header">Lịch thi các học phần phụ trách</div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead><tr><th>Học phần</th><th>Ngày thi</th><th>Ca thi</th><th>Giờ thi</th><th>Phòng thi</th><th>Hình thức</th></tr></thead>
              <tbody>{exam_trs}</tbody>
            </table>
          </div>
        </div>"""
        return _render_lecturer_shell(user, tab, body_html, msg=msg, err=err)

    # --- 4. THÔNG BÁO ---
    if tab == "notices":
        n_html = ""
        try:
            n_rows = conn.execute("SELECT title, content, created_at FROM system_notices WHERE is_active = 1 ORDER BY id DESC").fetchall()
            n_html = "".join(
                f"""<div style="padding:12px 14px; border-bottom:1px solid #e2e8f0;">
                  <div style="font-weight:700; color:#0b3b60; margin-bottom:4px;">&bull; {_esc(r['title'])}</div>
                  <div style="font-size:13.5px; color:#334155;">{_esc(r['content'])}</div>
                </div>"""
                for r in n_rows
            )
        except Exception:
            n_html = ""
        if not n_html:
            n_html = '<div class="empty-state" style="padding:20px;">Không có thông báo mới.</div>'
        body_html = f'<div class="portal-panel"><div class="portal-panel-header">Thông báo hệ thống</div><div class="portal-panel-body" style="padding:0;">{n_html}</div></div>'
        return _render_lecturer_shell(user, tab, body_html, msg=msg, err=err)

    # --- DASHBOARD (4 ICON) ---
    tile_css = "display:flex; flex-direction:column; align-items:center; justify-content:center; padding:14px 8px; border:1px solid #cbd5e1; border-radius:8px; background:#f8fafc; text-decoration:none; color:#0f172a; font-size:12.5px; font-weight:600; text-align:center;"
    ico_css = "display:inline-flex; align-items:center; justify-content:center; width:44px; height:44px; border-radius:8px; background:#0b5fa5; color:#fff; font-size:19px; margin-bottom:7px;"
    dash_notice = ""
    try:
        n_rows = conn.execute("SELECT title, content FROM system_notices WHERE is_active = 1 ORDER BY id DESC LIMIT 3").fetchall()
        if n_rows:
            dash_notice = "".join(f"<div style='margin-bottom:6px;'><strong>&bull; {_esc(r['title'])}:</strong> {_esc(r['content'])}</div>" for r in n_rows)
    except Exception:
        dash_notice = ""
    if not dash_notice:
        dash_notice = "Không có thông tin thông báo."

    dash_html = f"""
    <div class="portal-panel">
      <div class="portal-panel-body" style="display:flex; gap:16px; flex-wrap:wrap; align-items:flex-start;">
        <div style="display:grid; grid-template-columns:repeat(5, 120px); gap:12px;">
          <a href="/?tab=profile" style="{tile_css}"><span style="{ico_css}">&#128100;</span>Thông tin giảng viên</a>
          <a href="/?tab=classes" style="{tile_css}"><span style="{ico_css}">&#128218;</span>Lớp giảng dạy</a>
          <a href="/?tab=grades" style="{tile_css}"><span style="{ico_css}">&#128221;</span>Nhập điểm</a>
          <a href="/?tab=schedule" style="{tile_css}"><span style="{ico_css}">&#128197;</span>Lịch dạy &amp; Thi</a>
          <a href="/?tab=notices" style="{tile_css}"><span style="{ico_css}">&#128226;</span>Thông báo</a>
        </div>
        <div style="flex:1; min-width:240px; border:1px solid #cbd5e1; border-radius:8px; padding:12px 14px; background:#fff;">
          <div style="display:inline-block; background:#1e5aa8; color:#fff; font-size:12px; font-weight:600; padding:3px 10px; border-radius:4px; margin-bottom:8px;">Thông báo</div>
          <div style="font-size:13px; color:#475569;">{dash_notice}</div>
        </div>
      </div>
    </div>"""
    return _render_lecturer_shell(user, "dashboard", dash_html, msg=msg, err=err)


async def lecturer_save_grades(
    request: Request,
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_lecturer_cookie(request):
        return RedirectResponse("/?err=" + quote_plus("Không có quyền Giảng viên."), status_code=303)

    form = await request.form()
    section_id = int(form.get("section_id", 0) or 0)
    user = _current_user(request.cookies.get("dkmh_lecturer_token"))
    sec = next((r for r in (_get_lecturer_sections(conn, user) if user else []) if r["id"] == section_id), None)
    if not sec:
        return RedirectResponse("/?tab=classes&err=" + quote_plus("Bạn không phụ trách lớp này."), status_code=303)
    course_id = sec["course_id"]
    semester = sec["semester"]
    allowed = {r[0] for r in conn.execute("SELECT student_id FROM enrollments WHERE section_id = ? AND status IN ('ENROLLED', 'REGISTERED')", (section_id,))}

    ar_cols = {r[1] for r in conn.execute("PRAGMA table_info(academic_records)")}
    has_sem = "semester" in ar_cols

    saved = 0
    for key, val in form.items():
        if not key.startswith("grade_"):
            continue
        raw = str(val).strip()
        if raw == "":
            continue
        try:
            g = float(raw)
            if g < 0 or g > 10:
                continue
        except ValueError:
            continue
        sid = int(key.split("_", 1)[1])
        if sid not in allowed:
            continue
        passed = 1 if g >= 4.0 else 0

        existing = conn.execute(
            "SELECT id FROM academic_records WHERE student_id = ? AND course_id = ?",
            (sid, course_id),
        ).fetchone()
        if existing:
            if has_sem:
                conn.execute(
                    "UPDATE academic_records SET grade = ?, passed = ?, semester = ? WHERE id = ?",
                    (g, passed, semester, existing[0]),
                )
            else:
                conn.execute(
                    "UPDATE academic_records SET grade = ?, passed = ? WHERE id = ?",
                    (g, passed, existing[0]),
                )
        else:
            if has_sem:
                conn.execute(
                    "INSERT INTO academic_records (student_id, course_id, semester, grade, passed) VALUES (?, ?, ?, ?, ?)",
                    (sid, course_id, semester, g, passed),
                )
            else:
                conn.execute(
                    "INSERT INTO academic_records (student_id, course_id, grade, passed) VALUES (?, ?, ?, ?)",
                    (sid, course_id, g, passed),
                )
        saved += 1

    conn.commit()
    return RedirectResponse(
        f"/?tab=grades&section_id={section_id}&msg=" + quote_plus(f"Đã lưu điểm cho {saved} sinh viên."),
        status_code=303,
    )


@router.post("/web/login")
def lecturer_web_login(
    username: str = Form(...),
    password: str = Form(...),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    try:
        user = AuthService(conn).authenticate(username, password)
        if str(user.get("role", "")).upper() not in ("LECTURER", "ADMIN"):
            return RedirectResponse("/?err=" + quote_plus("Tài khoản sinh viên vui lòng đăng nhập ở Cổng Sinh viên (8002)."), status_code=303)
        token = issue_token(user)
    except Exception as exc:
        return RedirectResponse("/?err=" + quote_plus(str(exc)), status_code=303)
    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(LECTURER_COOKIE_NAME, token, max_age=300, httponly=True, samesite="lax")
    return resp


@router.post("/web/logout")
def lecturer_web_logout():
    resp = RedirectResponse("/?msg=" + quote_plus("Đã đăng xuất."), status_code=303)
    resp.delete_cookie(LECTURER_COOKIE_NAME)
    return resp


# ===== NHAP DIEM BANG EXCEL =====
WEIGHTS = ("0.1", "0.3", "0.6")  # chuyen can, giua ky, cuoi ky


def _xl_back(sid, key, text):
    return RedirectResponse(f"/web/lecturer/excel?section_id={sid}&{key}=" + quote_plus(text), status_code=303)


def _xl_context(request, conn, section_id):
    conn.execute("CREATE TABLE IF NOT EXISTS grade_sheets (section_id INTEGER, student_id INTEGER, cc REAL, gk REAL, ck REAL, total REAL, PRIMARY KEY (section_id, student_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS grade_locks (section_id INTEGER PRIMARY KEY, locked_by TEXT, locked_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    user = _current_user(request.cookies.get("dkmh_lecturer_token"))
    if not user or str(user.get("role", "")).upper() not in ("LECTURER", "ADMIN"):
        return None, [], None
    sections = _get_lecturer_sections(conn, user)
    if section_id:
        sec = next((s for s in sections if s["id"] == section_id), None)
    else:
        sec = sections[0] if sections else None
    return user, sections, sec


def _xl_students(conn, section_id):
    return conn.execute(
        """SELECT st.id, st.student_code, st.full_name, g.cc, g.gk, g.ck, g.total
           FROM enrollments e JOIN students st ON st.id = e.student_id
           LEFT JOIN grade_sheets g ON g.section_id = e.section_id AND g.student_id = st.id
           WHERE e.section_id = ? AND e.status IN ('ENROLLED', 'REGISTERED') ORDER BY st.student_code""",
        (section_id,),
    ).fetchall()


def _xl_locked(conn, section_id):
    return conn.execute("SELECT 1 FROM grade_locks WHERE section_id = ?", (section_id,)).fetchone() is not None


def _xl_letter(t):
    for low, letter, four in ((8.5, "A", 4.0), (7.0, "B", 3.0), (5.5, "C", 2.0), (4.0, "D", 1.0)):
        if t >= low:
            return letter, four
    return "F", 0.0


def _xl_config(conn, section_id, kind, hs1):
    conn.execute("CREATE TABLE IF NOT EXISTS grade_config (section_id INTEGER PRIMARY KEY, kind TEXT, hs1 INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS grade_raw (section_id INTEGER, student_id INTEGER, data TEXT, PRIMARY KEY (section_id, student_id))")
    old = conn.execute("SELECT kind, hs1 FROM grade_config WHERE section_id = ?", (section_id,)).fetchone()
    if old and (old[0], old[1]) != (kind, hs1):
        conn.execute("DELETE FROM grade_sheets WHERE section_id = ?", (section_id,))
        conn.execute("DELETE FROM grade_raw WHERE section_id = ?", (section_id,))
    conn.execute("INSERT OR REPLACE INTO grade_config VALUES (?, ?, ?)", (section_id, kind, hs1))


@router.get("/web/lecturer/excel", response_class=HTMLResponse)
def lecturer_excel_page(request: Request, section_id: int = 0, msg: str = "", err: str = "",
                        conn: sqlite3.Connection = Depends(_get_db_from_app)):
    import json
    user, sections, sec = _xl_context(request, conn, section_id)
    if not user:
        return RedirectResponse("/", status_code=303)
    if not sec:
        return _render_lecturer_shell(user, "grades", '<div class="portal-panel"><div class="portal-panel-body">Không có lớp phù hợp.</div></div>', msg=msg, err=err)

    sid = sec["id"]
    conn.execute("CREATE TABLE IF NOT EXISTS grade_config (section_id INTEGER PRIMARY KEY, kind TEXT, hs1 INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS grade_raw (section_id INTEGER, student_id INTEGER, data TEXT, PRIMARY KEY (section_id, student_id))")
    cfg = conn.execute("SELECT kind, hs1 FROM grade_config WHERE section_id = ?", (sid,)).fetchone()
    kind, hs1 = (cfg[0], cfg[1]) if cfg else ("", "")
    saved = dict(conn.execute("SELECT student_id, data FROM grade_raw WHERE section_id = ?", (sid,)).fetchall())
    locked = _xl_locked(conn, sid)
    students = _xl_students(conn, sid)
    off = "" if students else "disabled"

    css = """<style>
    .xl-tabs{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}
    .xl-tabs a{padding:6px 14px;border:1px solid #cbd5e1;border-radius:20px;color:#1e3a5f;text-decoration:none;font-weight:600}
    .xl-tabs a.on{background:#1e5aa8;border-color:#1e5aa8;color:#fff}
    .xl-bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding:12px;margin-bottom:12px;border:1px solid #dbe3ee;border-radius:8px;background:#f8fafc}
    .xl-bar select,.xl-bar input,.xl-wrap input{padding:6px;border:1px solid #cbd5e1;border-radius:6px;background:#fff}
    .xl-bar .btn{text-decoration:none}
    .xl-wrap{overflow-x:auto;margin-bottom:12px}
    .xl-wrap table{width:100%;border-collapse:collapse}
    .xl-wrap th,.xl-wrap td{text-align:center}
    .xl-wrap td:nth-child(3){text-align:left;white-space:nowrap}
    .xl-wrap input{width:52px;text-align:center}
    </style>"""

    tabs = "".join(
        f'<a class="{"on" if s["id"] == sid else ""}" href="/web/lecturer/excel?section_id={s["id"]}">{_esc(s["section_code"])}</a>'
        for s in sections
    )
    show = lambda v: _esc("" if v is None else str(v))
    rows = ""
    for i, r in enumerate(students, 1):
        cells = json.loads(saved.get(r[0]) or "[]") or [None] * 7
        letter, four = _xl_letter(r[6]) if r[6] is not None else ("", "")
        tds = "".join(
            f"<td>{show(v)}</td>" if locked else
            f'<td><input type="text" inputmode="decimal" name="v_{r[0]}_{k}" value="{show(v)}"></td>'
            for k, v in enumerate(cells)
        )
        rows += (f"<tr><td>{i}</td><td>{_esc(r[1])}</td><td>{_esc(r[2])}</td>{tds}"
                 f"<td>{show(r[4])}</td><td><strong>{show(r[6])}</strong></td><td>{four}</td><td>{letter}</td></tr>")
    rows = rows or '<tr><td colspan="14" style="padding:24px">Lớp chưa có sinh viên đăng ký.</td></tr>'

    table = f"""<div class="xl-wrap"><table class="data-table">
      <tr><th>Stt</th><th>Mã SV</th><th>Họ tên</th><th>ĐCC</th><th>KT1</th><th>KT2</th><th>KT3</th><th>BTL</th><th>ĐTH</th><th>ĐTHP</th><th>ĐQT</th><th>Tổng</th><th>Hệ 4</th><th>Chữ</th></tr>
      {rows}</table></div>"""

    if locked:
        content = '<div class="xl-bar"><strong>&#128274; Bảng điểm đã khóa</strong></div>' + table
    else:
        options = "".join(
            f'<option value="{v}" {"selected" if v == kind else ""}>{t}</option>'
            for v, t in (("", "-- Loại học phần --"), ("LT", "Lý thuyết"), ("LTTH", "Lý thuyết + thực hành"), ("TH", "Thực hành"))
        )
        pick = f"""<select name="kind" required>{options}</select>
          <input type="number" name="hs1" min="0" max="9" value="{hs1}" placeholder="hs1" style="width:70px">"""
        content = f"""
        <form class="xl-bar" method="post" action="/web/lecturer/excel/import" enctype="multipart/form-data">
          <input type="hidden" name="section_id" value="{sid}">
          <a class="btn btn-sm btn-primary" href="/web/lecturer/excel/template?section_id={sid}">Tải file Excel</a>
          {pick}
          <input type="file" name="file" accept=".xlsx" required>
          <button class="btn btn-sm btn-primary" {off}>Tải lên</button>
        </form>
        <form method="post" action="/web/lecturer/excel/save">
          <input type="hidden" name="section_id" value="{sid}">
          <div class="xl-bar">Sửa trực tiếp: {pick}
            <button class="btn btn-sm btn-primary" {off}>Lưu điểm</button></div>
          {table}
        </form>
        <form method="post" action="/web/lecturer/excel/lock" onsubmit="return confirm('Hãy Lưu điểm trước. Khóa rồi không sửa được. Khóa?')">
          <input type="hidden" name="section_id" value="{sid}">
          <button class="btn btn-sm btn-primary" {off}>&#128274; Khóa điểm</button>
        </form>"""

    body = f"""{css}<div class="portal-panel">
      <div class="portal-panel-header">Nhập điểm: {_esc(sec['section_code'])} - {_esc(sec['course_name'])}</div>
      <div class="portal-panel-body"><div class="xl-tabs">{tabs}</div>{content}</div></div>"""
    return _render_lecturer_shell(user, "grades", body, msg=msg, err=err)


@router.post("/web/lecturer/excel/save")
async def lecturer_excel_save(request: Request, conn: sqlite3.Connection = Depends(_get_db_from_app)):
    import json
    from decimal import Decimal, ROUND_HALF_UP

    form = await request.form()
    section_id = int(form.get("section_id") or 0)
    user, _, sec = _xl_context(request, conn, section_id)
    if not sec:
        return RedirectResponse("/", status_code=303)
    if _xl_locked(conn, section_id):
        return _xl_back(section_id, "err", "Bảng điểm đã khóa.")
    kind = str(form.get("kind") or "")
    try:
        hs1 = 0 if kind == "TH" else int(form.get("hs1") or 0)
    except ValueError:
        hs1 = -1
    if kind not in ("LT", "LTTH", "TH") or (kind != "TH" and not 1 <= hs1 <= 9):
        return _xl_back(section_id, "err", "Chọn loại học phần và nhập hs1 từ 1 đến 9.")

    _xl_config(conn, section_id, kind, hs1)
    r1 = lambda v: None if v is None else float(v.quantize(Decimal("0.1"), ROUND_HALF_UP))
    count, errors = 0, []
    for r in _xl_students(conn, section_id):
        if f"v_{r[0]}_0" not in form:
            continue
        cells = [str(form.get(f"v_{r[0]}_{k}") or "").strip().replace(",", ".") or None for k in range(7)]
        key = (section_id, r[0])
        if all(v is None for v in cells):
            conn.execute("DELETE FROM grade_sheets WHERE section_id = ? AND student_id = ?", key)
            conn.execute("DELETE FROM grade_raw WHERE section_id = ? AND student_id = ?", key)
            continue
        try:
            cc, dqt, thp, total = _xl_compute(cells, kind, hs1)
        except Exception as exc:
            errors.append(f"{r[1]}: {exc if type(exc) is ValueError else 'điểm không hợp lệ'}")
            continue
        conn.execute("INSERT OR REPLACE INTO grade_sheets VALUES (?, ?, ?, ?, ?, ?)", (*key, r1(cc), r1(dqt), r1(thp), r1(total)))
        conn.execute("INSERT OR REPLACE INTO grade_raw VALUES (?, ?, ?)", (*key, json.dumps(cells)))
        count += 1
    conn.commit()
    if errors:
        return _xl_back(section_id, "err", f"Đã lưu {count} sinh viên. Chưa lưu: " + "; ".join(errors[:5]))
    return _xl_back(section_id, "msg", f"Đã lưu điểm cho {count} sinh viên.")


@router.get("/web/lecturer/excel/template")
def lecturer_excel_template(request: Request, section_id: int, conn: sqlite3.Connection = Depends(_get_db_from_app)):
    import io, json
    from openpyxl import Workbook
    from fastapi.responses import Response

    user, _, sec = _xl_context(request, conn, section_id)
    if not sec:
        return RedirectResponse("/", status_code=303)
    conn.execute("CREATE TABLE IF NOT EXISTS grade_raw (section_id INTEGER, student_id INTEGER, data TEXT, PRIMARY KEY (section_id, student_id))")
    old = dict(conn.execute("SELECT student_id, data FROM grade_raw WHERE section_id = ?", (section_id,)).fetchall())
    wb = Workbook()
    ws = wb.active
    ws.append(["Mã SV", "Họ và tên", "ĐCC", "KT1", "KT2", "KT3", "BTL", "ĐTH", "ĐTHP"])
    for r in _xl_students(conn, section_id):
        ws.append([r[1], r[2], *[None if v is None or str(v).strip() == "" else float(str(v).replace(",", ".")) for v in json.loads(old.get(r[0]) or "[]")]])
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 30
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="diem_lop_{section_id}.xlsx"'})


def _xl_score(v):
    from decimal import Decimal
    if v is None or str(v).strip() == "":
        return None
    d = Decimal(str(v).strip().replace(",", "."))
    if not 0 <= d <= 10:
        raise ValueError("điểm ngoài 0-10")
    return d


def _xl_compute(cells, kind, hs1):
    cc, k1, k2, k3, btl, th, thp = [_xl_score(v) for v in cells]
    tests = [v for v in (k1, k2, k3) if v is not None]
    kt = btl if btl is not None else (sum(tests) / len(tests) if len(tests) >= 2 else None)
    dqt = None
    if kind == "LT" and cc is not None and kt is not None:
        dqt = (cc + kt * 2) / 3
    elif kind == "LTTH" and None not in (cc, kt, th):
        dqt = (cc + kt * 2 + th * 2) / 5
    total = None
    if thp is not None and (kind == "TH" or dqt is not None):
        total = ((dqt or 0) * hs1 + thp * (10 - hs1)) / 10
    return cc, dqt, thp, total


@router.post("/web/lecturer/excel/import")
async def lecturer_excel_import(request: Request, conn: sqlite3.Connection = Depends(_get_db_from_app)):
    import io, json
    from decimal import Decimal, ROUND_HALF_UP
    from openpyxl import load_workbook

    form = await request.form()
    section_id = int(form.get("section_id") or 0)
    user, _, sec = _xl_context(request, conn, section_id)
    if not sec:
        return RedirectResponse("/", status_code=303)
    if _xl_locked(conn, section_id):
        return _xl_back(section_id, "err", "Bảng điểm đã khóa.")
    kind = str(form.get("kind") or "")
    try:
        hs1 = 0 if kind == "TH" else int(form.get("hs1") or 0)
    except ValueError:
        hs1 = -1
    if kind not in ("LT", "LTTH", "TH") or (kind != "TH" and not 1 <= hs1 <= 9):
        return _xl_back(section_id, "err", "Chọn loại học phần và nhập hs1 từ 1 đến 9.")
    try:
        data = await form["file"].read()
        ws = load_workbook(io.BytesIO(data), data_only=True).active
        if ws.max_column < 9 or ws.cell(1, 9).value != "ĐTHP":
            raise ValueError
        sheet = list(ws.iter_rows(min_row=2, values_only=True))
    except Exception:
        return _xl_back(section_id, "err", "File không đúng mẫu mới. Hãy tải lại file mẫu.")

    ids = {str(r[1]).strip().upper(): r[0] for r in _xl_students(conn, section_id)}
    good, raws, errors, seen = [], [], [], set()
    for n, row in enumerate(sheet, 2):
        if not row or not row[0]:
            continue
        code = str(row[0]).strip().upper()
        if code not in ids or code in seen:
            errors.append(f"Dòng {n}: {code} không thuộc lớp hoặc bị trùng.")
            continue
        seen.add(code)
        try:
            cc, dqt, thp, total = _xl_compute(row[2:9], kind, hs1)
        except Exception as exc:
            errors.append(f"Dòng {n}: {exc if type(exc) is ValueError else 'điểm không hợp lệ'}.")
            continue
        r1 = lambda v: None if v is None else float(v.quantize(Decimal("0.1"), ROUND_HALF_UP))
        good.append((section_id, ids[code], r1(cc), r1(dqt), r1(thp), r1(total)))
        raws.append((section_id, ids[code], json.dumps([None if v is None else str(v) for v in row[2:9]])))

    if errors or not good:
        return _xl_back(section_id, "err", "Chưa lưu gì. " + " ".join(errors[:5] or ["File không có dữ liệu."]))
    conn.execute("CREATE TABLE IF NOT EXISTS grade_raw (section_id INTEGER, student_id INTEGER, data TEXT, PRIMARY KEY (section_id, student_id))")
    _xl_config(conn, section_id, kind, hs1)
    conn.executemany("INSERT OR REPLACE INTO grade_sheets VALUES (?, ?, ?, ?, ?, ?)", good)
    conn.executemany("INSERT OR REPLACE INTO grade_raw VALUES (?, ?, ?)", raws)
    conn.commit()
    return _xl_back(section_id, "msg", f"Đã nhập và tính điểm cho {len(good)} sinh viên.")


@router.post("/web/lecturer/excel/lock")
async def lecturer_excel_lock(request: Request, conn: sqlite3.Connection = Depends(_get_db_from_app)):
    form = await request.form()
    section_id = int(form.get("section_id") or 0)
    user, _, sec = _xl_context(request, conn, section_id)
    if not sec:
        return RedirectResponse("/", status_code=303)
    if _xl_locked(conn, section_id):
        return _xl_back(section_id, "err", "Bảng điểm đã khóa.")
    students = _xl_students(conn, section_id)
    if not students or any(r[6] is None or not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'grade_raw'").fetchone() or not conn.execute("SELECT 1 FROM grade_raw WHERE section_id = ? AND student_id = ?", (section_id, r[0])).fetchone() for r in students):
        return _xl_back(section_id, "err", "Cần đủ điểm cho mọi sinh viên trước khi khóa.")

    has_sem = "semester" in {r[1] for r in conn.execute("PRAGMA table_info(academic_records)")}
    for r in students:
        values = {"grade": r[6], "passed": 1 if r[6] >= 4.0 else 0}
        if has_sem:
            values["semester"] = sec["semester"]
        old = conn.execute("SELECT id FROM academic_records WHERE student_id = ? AND course_id = ?", (r[0], sec["course_id"])).fetchone()
        if old:
            sets = ", ".join(f"{k} = ?" for k in values)
            conn.execute(f"UPDATE academic_records SET {sets} WHERE id = ?", (*values.values(), old[0]))
        else:
            values.update(student_id=r[0], course_id=sec["course_id"])
            marks = ", ".join("?" for _ in values)
            conn.execute(f"INSERT INTO academic_records ({', '.join(values)}) VALUES ({marks})", tuple(values.values()))
    conn.execute("INSERT INTO grade_locks (section_id, locked_by) VALUES (?, ?)", (section_id, str(user.get("sub"))))
    conn.commit()
    return _xl_back(section_id, "msg", "Đã khóa điểm.")
