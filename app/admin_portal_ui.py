ADMIN_COOKIE_NAME = "dkmh_admin_token"
"""Giao diện & routes riêng cho Cổng Quản trị (Admin Portal - port 8003)."""

import sqlite3
from typing import Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, Cookie, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from src.services.auth_service import AuthService, hash_password, issue_token, verify_token
from .web_ui import (
    AUTH_COOKIE_NAME,
    _current_user,
    _esc,
    _get_db_from_app,
    _render_auth_page,
    web_home as _student_web_home,
)

router = APIRouter()


def _get_active_nh_hk(conn: sqlite3.Connection) -> tuple[str, str]:
    try:
        rows = {
            r[0]: r[1]
            for r in conn.execute(
                "SELECT key, value FROM system_config WHERE key IN ('active_academic_year', 'active_semester')"
            ).fetchall()
        }
        return (rows.get("active_academic_year") or "2026-2027", rows.get("active_semester") or "1")
    except Exception:
        return ("2026-2027", "1")



def _ensure_lecturers_schema(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS lecturers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lecturer_code TEXT,
            full_name TEXT NOT NULL DEFAULT '',
            email TEXT,
            phone TEXT DEFAULT '',
            department TEXT DEFAULT 'Khoa Tin học',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(lecturers)")}
    for name, cdef in (
        ("lecturer_code", "TEXT DEFAULT ''"),
        ("full_name", "TEXT DEFAULT ''"),
        ("email", "TEXT DEFAULT ''"),
        ("phone", "TEXT DEFAULT ''"),
        ("department", "TEXT DEFAULT 'Khoa Tin học'"),
    ):
        if name not in cols:
            conn.execute(f"ALTER TABLE lecturers ADD COLUMN {name} {cdef}")
    conn.commit()



def _require_admin_cookie(request: Request):
    tok = request.cookies.get(ADMIN_COOKIE_NAME)
    if not tok:
        return None
    try:
        u = verify_token(tok)
        return u if str(u.get("role", "")).upper() == "ADMIN" else None
    except Exception:
        return None


def _render_admin_shell(user: dict, tab: str, body_html: str, msg: str = "", err: str = "", nh: str = "2026-2027", hk: str = "1") -> HTMLResponse:
    notice_html = ""
    if msg:
        notice_html = f'<div class="toast success" style="position:static;margin-bottom:12px;">{_esc(msg)}</div>'
    elif err:
        notice_html = f'<div class="toast error" style="position:static;margin-bottom:12px;">{_esc(err)}</div>'

    nav_item = (
        ''
        if tab in ("info", "dashboard")
        else '<a href="/" class="nav-tab" style="text-decoration:none;">&larr; Trang Quản trị</a>'
    )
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
      <div class="topbar-left"><div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
          <span class="portal-badge">Hệ: Đại học (Tín chỉ)</span>
          <form method="post" action="/web/admin/term/save" style="display:flex; align-items:center; gap:5px; margin:0; font-size:12px;">
            <span>NH:</span>
            <input type="text" name="academic_year" value="{_esc(nh)}" required style="width:82px; padding:2px 6px; border:1px solid #93c5fd; border-radius:4px; font-size:12px; text-align:center;" />
            <span>HK:</span>
            <select name="semester" style="padding:2px 4px; border:1px solid #93c5fd; border-radius:4px; font-size:12px;">
              <option value="1" {"selected" if hk == "1" else ""}>1</option>
              <option value="2" {"selected" if hk == "2" else ""}>2</option>
              <option value="3" {"selected" if hk == "3" else ""}>3</option>
            </select>
            <button type="submit" class="topbar-reset-btn" style="padding:2px 8px; font-size:11.5px;">Lưu</button>
          </form>
        </div></div>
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
      <div class="nav-tabs">{nav_item}</div>
    </div>
  </nav>
  <main class="main-container">
    {notice_html}
    {body_html}
  </main>
  <footer class="portal-footer"><span>Hệ Thống Quản lý Và Đăng ký Học Phần - Nhóm 15</span></footer>
</body>
</html>""")


@router.get("/", response_class=HTMLResponse)
def admin_home(
    request: Request,
    tab: str = Query("info"),
    student_id: Optional[int] = Query(None),
    keyword: str = Query(""),
    week: int = Query(1, ge=1, le=15),
    class_id: str = Query(""),
    msg: str = Query(""),
    err: str = Query(""),
    dkmh_admin_token: Optional[str] = Cookie(default=None),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
) -> HTMLResponse:
    user = _current_user(dkmh_admin_token)
    if not user:
        return HTMLResponse(_render_auth_page(msg=msg, err=err))

    cur_nh, cur_hk = _get_active_nh_hk(conn)
    if str(user.get("role", "")).upper() != "ADMIN":
        return _render_admin_shell(
            user, tab,
            '<div class="portal-panel"><div class="portal-panel-body" style="color:#b91c1c;">Tài khoản này không có quyền truy cập Cổng Quản trị (Admin).</div></div>',
        )

    if tab in ("admin", "report"):
        resp = _student_web_home(request, tab=tab, student_id=student_id, keyword=keyword, week=week, class_id=class_id, msg=msg, err=err, dkmh_token=dkmh_admin_token, conn=conn)
        if tab == "admin":
            html = resp.body.decode("utf-8", errors="ignore")
            hide_css = '<style>#create-form { display:none !important; }</style>'
            link_btn = '<div style="margin:10px 0 6px 0;"><a href="/?tab=admin_sections" class="btn btn-sm btn-primary" style="text-decoration:none;">&#128197; Mở lớp &amp; Phân công GV &rarr;</a></div>'
            html = html.replace('<h3>Tạo lớp học phần</h3>', hide_css + link_btn, 1)
            new_resp = HTMLResponse(content=html, status_code=resp.status_code, headers={"Cache-Control": "no-store"})
            new_resp.raw_headers = [
                (k, v) for k, v in resp.raw_headers
                if k.lower() != b"content-length" and not (k.lower() == b"set-cookie" and v.startswith(b"dkmh_token="))
            ]
            return new_resp
        resp.raw_headers = [(k, v) for k, v in resp.raw_headers if not (k.lower() == b"set-cookie" and v.startswith(b"dkmh_token="))]
        return resp

    if tab == "admin_students":
        kw = keyword.strip().lower()
        yr_f = request.query_params.get("year", "").strip()
        st_rows = conn.execute(
            "SELECT id, student_code, full_name, email, class_group, academic_year, major FROM students ORDER BY id ASC"
        ).fetchall()
        filtered = []
        for r in st_rows:
            if yr_f.isdigit() and int(r["academic_year"] or 0) != int(yr_f):
                continue
            if kw and kw not in f"{r['student_code']} {r['full_name']} {r['class_group'] or ''}".lower():
                continue
            filtered.append(r)

        st_trs = ""
        for r in filtered:
            st_trs += f"""
            <tr>
              <td style="text-align:center;">{r["id"]}</td>
              <td><strong>{_esc(r["student_code"])}</strong></td>
              <td>{_esc(r["full_name"])}</td>
              <td style="text-align:center;">{_esc(r["class_group"] or "---")}</td>
              <td>{_esc(r["major"] or "---")}</td>
              <td style="text-align:center;">Năm {r["academic_year"] or 1}</td>
              <td>{_esc(r["email"] or "")}</td>
              <td style="text-align:center;">
                <form method="post" action="/web/admin/students/delete" style="margin:0;" onsubmit="return confirm('Xóa hồ sơ sinh viên này?');">
                  <input type="hidden" name="student_id" value="{r["id"]}" />
                  <button type="submit" class="btn btn-sm btn-danger-outline">Xóa</button>
                </form>
              </td>
            </tr>"""
        if not st_trs:
            st_trs = '<tr><td colspan="8" class="empty-state">Không có sinh viên nào phù hợp.</td></tr>'

        show_st_import = request.query_params.get("import_excel") == "1"
        st_import_html = """
        <div class="portal-panel" style="margin-bottom:14px; border:1px solid #15803d;">
          <div class="portal-panel-header" style="background:#15803d;">
            <span>Nhập danh sách sinh viên từ Excel (.xlsx)</span>
            <a href="/?tab=admin_students" class="btn btn-sm btn-outline" style="background:#fff; color:#15803d; text-decoration:none;">Đóng &times;</a>
          </div>
          <div class="portal-panel-body">
            <p style="margin:0 0 10px 0; font-size:13px; color:#334155;">
              Thứ tự cột dòng tiêu đề: <strong>Mã SV | Họ và tên | Email | Lớp | Ngành</strong>.
              <a href="/web/admin/students/template" style="color:#0b5fa5; font-weight:600; text-decoration:underline;">Tải file Excel mẫu (.xlsx)</a>
            </p>
            <form method="post" action="/web/admin/students/import-excel" enctype="multipart/form-data" style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
              <input type="file" name="file" accept=".xlsx" required style="padding:6px; border:1px solid #cbd5e1; border-radius:4px; background:#fff;" />
              <button type="submit" class="btn btn-sm btn-primary" style="background:#15803d; border-color:#15803d; padding:8px 16px;">Tải lên &amp; Nhập dữ liệu</button>
              <a href="/?tab=admin_students" class="btn btn-sm btn-outline" style="padding:8px;text-decoration:none;">Hủy</a>
            </form>
          </div>
        </div>""" if show_st_import else ""
        body_html = f"""
        {st_import_html}
        <div class="portal-panel">
          <div class="portal-panel-header">
            <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;"><span>Danh sách sinh viên ({len(filtered)})</span><a href="/?tab=admin_students&import_excel=1" class="btn btn-sm btn-outline" style="background:#fff; color:#15803d; text-decoration:none;">&#128196; Nhập Excel</a><a href="/web/admin/students/export-excel" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">&#11015; Xuất Excel</a></div>
            <form method="get" action="/" style="display:flex; gap:8px; margin:0;">
              <input type="hidden" name="tab" value="admin_students" />
              <input name="keyword" value="{_esc(keyword)}" placeholder="Tìm mã SV, tên, lớp..." style="padding:4px 8px; border-radius:4px; border:1px solid #cbd5e1; font-size:12.5px;" />
              <select name="year" style="padding:4px 8px; border-radius:4px; border:1px solid #cbd5e1; font-size:12.5px;">
                <option value="">Tất cả khóa</option>
                <option value="1" {"selected" if yr_f == "1" else ""}>Năm 1</option>
                <option value="2" {"selected" if yr_f == "2" else ""}>Năm 2</option>
                <option value="3" {"selected" if yr_f == "3" else ""}>Năm 3</option>
                <option value="4" {"selected" if yr_f == "4" else ""}>Năm 4</option>
              </select>
              <button type="submit" class="btn btn-sm btn-outline" style="background:#fff;">Lọc</button>
            </form>
          </div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead><tr><th style="width:45px;">ID</th><th>Mã SV</th><th>Họ và tên</th><th>Lớp</th><th>Ngành</th><th>Khóa</th><th>Email</th><th>Thao tác</th></tr></thead>
              <tbody>{st_trs}</tbody>
            </table>
          </div>
        </div>"""
        return _render_admin_shell(user, tab, body_html, msg=msg, err=err, nh=cur_nh, hk=cur_hk)

    if tab == "admin_notices":
        conn.execute(
            "CREATE TABLE IF NOT EXISTS system_notices (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, content TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        n_rows = conn.execute("SELECT id, title, content, is_active, created_at FROM system_notices ORDER BY id DESC").fetchall()
        n_trs = ""
        for r in n_rows:
            st = '<span style="color:#15803d;font-weight:600;">Đang hiện</span>' if r["is_active"] else '<span style="color:#64748b;">Đang ẩn</span>'
            lbl = "Ẩn" if r["is_active"] else "Hiện"
            n_trs += f"""
            <tr>
              <td style="text-align:center;">{r["id"]}</td>
              <td><strong>{_esc(r["title"])}</strong></td>
              <td>{_esc(r["content"])}</td>
              <td style="text-align:center;">{st}</td>
              <td style="display:flex; gap:6px; justify-content:center;">
                <form method="post" action="/web/admin/notices/toggle" style="margin:0;"><input type="hidden" name="notice_id" value="{r["id"]}" /><button type="submit" class="btn btn-sm btn-outline">{lbl}</button></form>
                <form method="post" action="/web/admin/notices/delete" style="margin:0;" onsubmit="return confirm('Xóa thông báo này?');"><input type="hidden" name="notice_id" value="{r["id"]}" /><button type="submit" class="btn btn-sm btn-danger-outline">Xóa</button></form>
              </td>
            </tr>"""
        if not n_trs:
            n_trs = '<tr><td colspan="5" class="empty-state">Chưa có thông báo nào.</td></tr>'

        body_html = f"""
        <div class="portal-panel" style="margin-bottom:14px;">
          <div class="portal-panel-header">Đăng thông báo mới lên Cổng Sinh viên</div>
          <div class="portal-panel-body">
            <form method="post" action="/web/admin/notices/create" style="display:grid; gap:10px;">
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Tiêu đề</label><input name="title" required placeholder="VD: Lịch đăng ký học phần HK1 2026-2027" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Nội dung thông báo</label><textarea name="content" rows="3" required placeholder="Nhập nội dung thông báo..." style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;"></textarea></div>
              <div><button type="submit" class="btn btn-sm btn-primary">+ Đăng thông báo</button></div>
            </form>
          </div>
        </div>
        <div class="portal-panel">
          <div class="portal-panel-header">Danh sách thông báo ({len(n_rows)})</div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead><tr><th style="width:45px;">ID</th><th style="width:220px;">Tiêu đề</th><th>Nội dung</th><th style="width:100px;">Trạng thái</th><th style="width:130px;">Thao tác</th></tr></thead>
              <tbody>{n_trs}</tbody>
            </table>
          </div>
        </div>"""
        return _render_admin_shell(user, tab, body_html, msg=msg, err=err, nh=cur_nh, hk=cur_hk)

    if tab == "admin_tuition":
        import math as _math
        conn.execute("""
            CREATE TABLE IF NOT EXISTS major_tuition (
                department TEXT PRIMARY KEY,
                base_fee_year1 INTEGER NOT NULL DEFAULT 450000,
                annual_increase_pct REAL NOT NULL DEFAULT 10.0,
                discount_pct INTEGER NOT NULL DEFAULT 0
            )
        """)
        found_depts = set()
        for r in conn.execute("SELECT DISTINCT department FROM courses WHERE department IS NOT NULL AND department != ''").fetchall():
            found_depts.add(r[0].strip())
        for r in conn.execute("SELECT DISTINCT major FROM students WHERE major IS NOT NULL AND major != ''").fetchall():
            found_depts.add(r[0].strip())
        existing_lower = {r[0].strip().lower() for r in conn.execute("SELECT department FROM major_tuition").fetchall()}
        for d in sorted(found_depts):
            if d.lower() in existing_lower:
                continue
            existing_lower.add(d.lower())
            disc = 100 if "sư phạm" in d.lower() else 0
            conn.execute(
                "INSERT OR IGNORE INTO major_tuition (department, base_fee_year1, annual_increase_pct, discount_pct) VALUES (?, 450000, 10.0, ?)",
                (d, disc),
            )
        conn.commit()

        conn.execute("CREATE TABLE IF NOT EXISTS system_config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        yr_row = conn.execute("SELECT value FROM system_config WHERE key = 'tuition_academic_year'").fetchone()
        tuition_year = yr_row[0] if yr_row else "2026-2027"

        def _vnd(v):
            return f"{int(_math.ceil(v / 50000.0) * 50000):,}".replace(",", ".")

        m_rows = conn.execute(
            "SELECT department, base_fee_year1, annual_increase_pct, discount_pct FROM major_tuition ORDER BY department ASC"
        ).fetchall()
        m_trs = ""
        for r in m_rows:
            base = float(r["base_fee_year1"])
            inc = float(r["annual_increase_pct"])
            rate = 1.0 + (inc / 100.0)
            y1 = base
            y2 = base * rate
            y3 = base * (rate ** 2)
            y4 = base * (rate ** 3)
            m_trs += f"""
            <tr>
              <td><strong>{_esc(r["department"])}</strong></td>
              <td style="text-align:right;">{_vnd(y1)}</td>
              <td style="text-align:right;">{_vnd(y2)}</td>
              <td style="text-align:right;">{_vnd(y3)}</td>
              <td style="text-align:right;">{_vnd(y4)}</td>
              <td style="text-align:center;">{inc:g}%</td>
              <td style="text-align:center;">{r["discount_pct"]}%</td>
              <td>
                <form method="post" action="/web/admin/tuition/major-save" style="display:flex; gap:4px; align-items:center; justify-content:center; margin:0; flex-wrap:wrap;">
                  <input type="hidden" name="department" value="{_esc(r["department"])}" />
                  <input type="number" name="base_fee_year1" value="{int(base)}" min="0" step="10000" title="Học phí cơ bản" style="width:95px; padding:4px; border:1px solid #cbd5e1; border-radius:4px; text-align:right;" />
                  <input type="number" name="annual_increase_pct" value="{inc:g}" min="0" max="100" step="0.5" title="% tăng/năm" style="width:55px; padding:4px; border:1px solid #cbd5e1; border-radius:4px; text-align:center;" />
                  <input type="number" name="discount_pct" value="{r["discount_pct"]}" min="0" max="100" title="% miễn giảm" style="width:55px; padding:4px; border:1px solid #cbd5e1; border-radius:4px; text-align:center;" />
                  <button type="submit" class="btn btn-sm btn-primary">Lưu</button>
                </form>
                <form method="post" action="/web/admin/tuition/major-delete" style="display:inline; margin-left:4px;" onsubmit="return confirm('Xóa ngành này?');"><input type="hidden" name="department" value="{_esc(r["department"])}" /><button type="submit" class="btn btn-sm btn-danger-outline">Xóa</button></form>
              </td>
            </tr>"""
        if not m_trs:
            m_trs = '<tr><td colspan="8" class="empty-state">Chưa có ngành nào. Hãy thêm ngành mới ở khung trên.</td></tr>'

        show_tu_create = request.query_params.get("create") == "1"
        tu_create_html = """
        <div class="portal-panel" style="margin-bottom:14px; border:1px solid #0b5fa5;">
          <div class="portal-panel-header">
            <span>Thêm / Cập nhật mức học phí cho Ngành</span>
            <a href="/?tab=admin_tuition" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">Đóng &times;</a>
          </div>
          <div class="portal-panel-body">
            <form method="post" action="/web/admin/tuition/major-save" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:10px; align-items:end;">
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Tên ngành</label><input name="department" required placeholder="VD: Sư phạm Toán" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Học phí cơ bản (VNĐ/TC)</label><input type="number" name="base_fee_year1" value="450000" min="0" step="10000" required style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Tăng mỗi năm (%)</label><input type="number" name="annual_increase_pct" value="10" min="0" max="100" step="0.5" required style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Miễn giảm (%)</label><input type="number" name="discount_pct" value="0" min="0" max="100" required style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div style="display:flex; gap:6px;">
                <button type="submit" class="btn btn-sm btn-primary" style="flex:1;padding:8px;">Lưu ngành</button>
                <a href="/?tab=admin_tuition" class="btn btn-sm btn-outline" style="padding:8px;text-decoration:none;">Hủy</a>
              </div>
            </form>
          </div>
        </div>""" if show_tu_create else ""
        body_html = f"""
        {tu_create_html}
        <div class="portal-panel">
          <div class="portal-panel-header"><div style="display:flex; align-items:center; gap:12px; flex-wrap:wrap;"><span>Bảng học phí theo Ngành &amp; Khóa (VNĐ / 1 tín chỉ)</span><form method="post" action="/web/admin/tuition/year-save" style="display:flex; align-items:center; gap:6px; margin:0; font-weight:400; font-size:12.5px;"><span>Áp dụng niên khóa:</span><input type="text" name="academic_year" value="{_esc(tuition_year)}" required placeholder="VD: 2026-2027" style="width:95px; padding:3px 6px; border:1px solid #cbd5e1; border-radius:4px; text-align:center;" /><button type="submit" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; padding:3px 8px;">Lưu</button></form></div><div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;"><a href="/web/admin/tuition/export-excel" class="btn btn-sm btn-outline" style="background:#fff; color:#15803d; text-decoration:none;">&#11015; Xuất Excel (DS học phí SV)</a><a href="/?tab=admin_tuition&create=1" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">Thay đổi</a></div></div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead>
                <tr>
                  <th>Ngành</th>
                  <th style="text-align:right;">Năm 1</th>
                  <th style="text-align:right;">Năm 2</th>
                  <th style="text-align:right;">Năm 3</th>
                  <th style="text-align:right;">Năm 4</th>
                  <th style="text-align:center;">Tăng/năm</th>
                  <th style="text-align:center;">Miễn giảm</th>
                  <th style="text-align:center; width:280px;">Học phí cơ bản / % tăng / % giảm</th>
                </tr>
              </thead>
              <tbody>{m_trs}</tbody>
            </table>
          </div>
        </div>"""
        return _render_admin_shell(user, tab, body_html, msg=msg, err=err, nh=cur_nh, hk=cur_hk)

    if tab == "admin_exams":
        conn.execute("CREATE TABLE IF NOT EXISTS exam_schedules (id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER UNIQUE, exam_date TEXT NOT NULL, exam_time TEXT NOT NULL, exam_shift TEXT NOT NULL, exam_room TEXT NOT NULL, exam_format TEXT NOT NULL)")
        enr_cols = {r[1] for r in conn.execute("PRAGMA table_info(enrollments)")}
        if "exam_stt" not in enr_cols:
            conn.execute("ALTER TABLE enrollments ADD COLUMN exam_stt INTEGER")
            conn.commit()

        courses_list = conn.execute("SELECT id, course_code, course_name FROM courses ORDER BY course_code ASC").fetchall()
        c_opts = "".join(f"<option value='{c['id']}'>{_esc(c['course_code'])} - {_esc(c['course_name'])}</option>" for c in courses_list)

        ex_rows = conn.execute(
            "SELECT es.*, c.course_code, c.course_name FROM exam_schedules es JOIN courses c ON es.course_id = c.id ORDER BY es.exam_date ASC, c.course_code ASC"
        ).fetchall()
        ex_trs = ""
        for r in ex_rows:
            ex_trs += f"""
            <tr>
              <td><strong>{_esc(r["course_code"])}</strong> - {_esc(r["course_name"])}</td>
              <td style="text-align:center;">{_esc(r["exam_date"])}</td>
              <td style="text-align:center;">{_esc(r["exam_shift"])}</td>
              <td style="text-align:center;">{_esc(r["exam_time"])}</td>
              <td style="text-align:center;">{_esc(r["exam_room"])}</td>
              <td style="text-align:center;">{_esc(r["exam_format"])}</td>
              <td style="display:flex; gap:6px; justify-content:center;">
                <form method="post" action="/web/admin/exams/assign-stt" style="margin:0;">
                  <input type="hidden" name="course_id" value="{r["course_id"]}" />
                  <button type="submit" class="btn btn-sm btn-primary">Chia STT</button>
                </form>
                <a class="btn btn-sm btn-outline" href="/?tab=admin_exams&course_id={r["course_id"]}" style="text-decoration:none;">DS SV</a>
                <form method="post" action="/web/admin/exams/delete" style="margin:0;" onsubmit="return confirm('Xóa lịch thi này?');">
                  <input type="hidden" name="exam_id" value="{r["id"]}" />
                  <button type="submit" class="btn btn-sm btn-danger-outline">Xóa</button>
                </form>
              </td>
            </tr>"""
        if not ex_trs:
            ex_trs = '<tr><td colspan="7" class="empty-state">Chưa có lịch thi nào được xếp.</td></tr>'

        sel_cid = request.query_params.get("course_id", "")
        roster_html = ""
        if sel_cid.isdigit():
            sv_list = conn.execute(
                "SELECT e.exam_stt, s.student_code, s.full_name, s.class_group FROM enrollments e JOIN class_sections cs ON e.section_id = cs.id JOIN students s ON e.student_id = s.id WHERE cs.course_id = ? AND e.status IN ('ENROLLED', 'REGISTERED') ORDER BY COALESCE(e.exam_stt, 9999) ASC, s.student_code ASC",
                (int(sel_cid),),
            ).fetchall()
            sv_trs = "".join(
                f"<tr><td style='text-align:center;'><strong>{r['exam_stt'] or 'Chưa chia'}</strong></td><td>{_esc(r['student_code'])}</td><td>{_esc(r['full_name'])}</td><td style='text-align:center;'>{_esc(r['class_group'] or '---')}</td></tr>"
                for r in sv_list
            ) or '<tr><td colspan="4" class="empty-state">Chưa có sinh viên nào đăng ký môn này.</td></tr>'
            roster_html = f"""
            <div class="portal-panel" style="margin-top:14px;">
              <div class="portal-panel-header">Danh sách STT phòng thi ({len(sv_list)} sinh viên)</div>
              <div class="portal-panel-body" style="padding:0;">
                <table class="data-table" style="width:100%; border-collapse:collapse;">
                  <thead><tr><th style="width:80px; text-align:center;">STT</th><th style="width:140px;">Mã SV</th><th>Họ và tên</th><th style="width:160px; text-align:center;">Lớp</th></tr></thead>
                  <tbody>{sv_trs}</tbody>
                </table>
              </div>
            </div>"""

        body_html = f"""
        <div class="portal-panel" style="margin-bottom:14px;">
          <div class="portal-panel-header">Xếp lịch thi học phần</div>
          <div class="portal-panel-body">
            <form method="post" action="/web/admin/exams/save" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:10px; align-items:end;">
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Học phần</label><select name="course_id" required style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;">{c_opts}</select></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Ngày thi</label><input name="exam_date" required placeholder="15/06/2026" value="15/06/2026" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Ca thi</label>
                <select name="exam_shift" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;">
                  <option value="Ca 1">Ca 1 (Sáng)</option>
                  <option value="Ca 2">Ca 2 (Sáng)</option>
                  <option value="Ca 3">Ca 3 (Chiều)</option>
                  <option value="Ca 4">Ca 4 (Chiều)</option>
                </select>
              </div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Giờ thi</label><input name="exam_time" required placeholder="07:30 - 09:00" value="07:30 - 09:00" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Phòng thi</label><input name="exam_room" required placeholder="P.301" value="P.301" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Hình thức</label>
                <select name="exam_format" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;">
                  <option value="Tự luận">Tự luận</option>
                  <option value="Trắc nghiệm">Trắc nghiệm</option>
                  <option value="Vấn đáp">Vấn đáp</option>
                  <option value="Thực hành">Thực hành</option>
                </select>
              </div>
              <div><button type="submit" class="btn btn-sm btn-primary" style="width:100%;padding:8px;">Lưu lịch thi</button></div>
            </form>
          </div>
        </div>
        <div class="portal-panel">
          <div class="portal-panel-header">Danh sách lịch thi ({len(ex_rows)})</div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead><tr><th>Học phần</th><th>Ngày thi</th><th>Ca thi</th><th>Giờ thi</th><th>Phòng thi</th><th>Hình thức</th><th>Phân STT &amp; Thao tác</th></tr></thead>
              <tbody>{ex_trs}</tbody>
            </table>
          </div>
        </div>
        {roster_html}"""
        return _render_admin_shell(user, tab, body_html, msg=msg, err=err, nh=cur_nh, hk=cur_hk)

    if tab == "admin_courses":
        cols_c = {r[1] for r in conn.execute("PRAGMA table_info(courses)")}
        if "study_year" not in cols_c:
            conn.execute("ALTER TABLE courses ADD COLUMN study_year INTEGER NOT NULL DEFAULT 1")
            conn.commit()
        kw = keyword.strip().lower()
        yr_f = request.query_params.get("year", "").strip()
        c_rows = conn.execute(
            "SELECT id, course_code, course_name, credits, department, study_year FROM courses ORDER BY study_year ASC, course_code ASC"
        ).fetchall()
        filtered = []
        for r in c_rows:
            if yr_f.isdigit() and int(r["study_year"] or 1) != int(yr_f):
                continue
            if kw and kw not in f"{r['course_code']} {r['course_name']} {r['department'] or ''}".lower():
                continue
            filtered.append(r)

        c_trs = ""
        for r in filtered:
            c_trs += f"""
            <tr>
              <td style="text-align:center;">{r["id"]}</td>
              <td><strong>{_esc(r["course_code"])}</strong></td>
              <td>{_esc(r["course_name"])}</td>
              <td style="text-align:center;">{r["credits"]}</td>
              <td>{_esc(r["department"] or "---")}</td>
              <td style="text-align:center;">Năm {r["study_year"] or 1}</td>
              <td style="text-align:center;">
                <form method="post" action="/web/admin/courses/delete" style="margin:0;" onsubmit="return confirm('Xóa học phần này?');">
                  <input type="hidden" name="course_id" value="{r["id"]}" />
                  <button type="submit" class="btn btn-sm btn-danger-outline">Xóa</button>
                </form>
              </td>
            </tr>"""
        if not c_trs:
            c_trs = '<tr><td colspan="7" class="empty-state">Không có học phần nào phù hợp.</td></tr>'

        show_c_create = False
        c_create_html = """
        <div class="portal-panel" style="margin-bottom:14px; border:1px solid #0b5fa5;">
          <div class="portal-panel-header">
            <span>Thêm học phần mới</span>
            <a href="/?tab=admin_courses" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">Đóng &times;</a>
          </div>
          <div class="portal-panel-body">
            <form method="post" action="/web/admin/courses/create" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:10px; align-items:end;">
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Mã học phần</label><input name="course_code" required placeholder="VD: INF04999" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Tên học phần</label><input name="course_name" required placeholder="Tên môn học" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Số tín chỉ</label><input name="credits" type="number" min="1" max="10" value="3" required style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Ngành / Khoa</label><input name="department" value="Khoa Tin học" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Năm học</label>
                <select name="study_year" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;">
                  <option value="1">Năm 1</option>
                  <option value="2">Năm 2</option>
                  <option value="3">Năm 3</option>
                  <option value="4">Năm 4</option>
                </select>
              </div>
              <div style="display:flex; gap:6px;">
                <button type="submit" class="btn btn-sm btn-primary" style="flex:1;padding:8px;">Tạo học phần</button>
                <a href="/?tab=admin_courses" class="btn btn-sm btn-outline" style="padding:8px;text-decoration:none;">Hủy</a>
              </div>
            </form>
          </div>
        </div>""" if show_c_create else ""

        show_c_import = request.query_params.get("import_excel") == "1"
        c_import_html = """
        <div class="portal-panel" style="margin-bottom:14px; border:1px solid #15803d;">
          <div class="portal-panel-header" style="background:#15803d;">
            <span>Nhập danh sách học phần từ Excel (.xlsx)</span>
            <a href="/?tab=admin_courses" class="btn btn-sm btn-outline" style="background:#fff; color:#15803d; text-decoration:none;">Đóng &times;</a>
          </div>
          <div class="portal-panel-body">
            <p style="margin:0 0 10px 0; font-size:13px; color:#334155;">
              Thứ tự cột dòng tiêu đề: <strong>Mã HP | Tên học phần | Số TC | Ngành / Khoa | Năm học (1-4)</strong>.
              <a href="/web/admin/courses/template" style="color:#0b5fa5; font-weight:600; text-decoration:underline;">Tải file Excel mẫu (.xlsx)</a>
            </p>
            <form method="post" action="/web/admin/courses/import-excel" enctype="multipart/form-data" style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
              <input type="file" name="file" accept=".xlsx" required style="padding:6px; border:1px solid #cbd5e1; border-radius:4px; background:#fff;" />
              <button type="submit" class="btn btn-sm btn-primary" style="background:#15803d; border-color:#15803d; padding:8px 16px;">Tải lên &amp; Nhập dữ liệu</button>
              <a href="/?tab=admin_courses" class="btn btn-sm btn-outline" style="padding:8px;text-decoration:none;">Hủy</a>
            </form>
          </div>
        </div>""" if show_c_import else ""

        body_html = f"""
        {c_create_html}
        {c_import_html}
        <div class="portal-panel">
          <div class="portal-panel-header">
            <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
              <span>Danh sách học phần ({len(filtered)})</span>
              
              <a href="/?tab=admin_courses&import_excel=1" class="btn btn-sm btn-outline" style="background:#fff; color:#15803d; text-decoration:none;">&#128196; Nhập Excel</a>
              <a href="/web/admin/courses/export-excel" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">&#11015; Xuất Excel</a>
              <a href="/?tab=admin_sections" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">&#128197; Mở lớp &amp; Phân công GV</a>
            </div>
            <form method="get" action="/" style="display:flex; gap:8px; margin:0;">
              <input type="hidden" name="tab" value="admin_courses" />
              <input name="keyword" value="{_esc(keyword)}" placeholder="Tìm mã môn, tên môn..." style="padding:4px 8px; border-radius:4px; border:1px solid #cbd5e1; font-size:12.5px;" />
              <select name="year" style="padding:4px 8px; border-radius:4px; border:1px solid #cbd5e1; font-size:12.5px;">
                <option value="">Tất cả năm</option>
                <option value="1" {"selected" if yr_f == "1" else ""}>Năm 1</option>
                <option value="2" {"selected" if yr_f == "2" else ""}>Năm 2</option>
                <option value="3" {"selected" if yr_f == "3" else ""}>Năm 3</option>
                <option value="4" {"selected" if yr_f == "4" else ""}>Năm 4</option>
              </select>
              <button type="submit" class="btn btn-sm btn-outline" style="background:#fff;">Lọc</button>
            </form>
          </div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead><tr><th style="width:45px;">ID</th><th>Mã HP</th><th>Tên học phần</th><th>Tín chỉ</th><th>Ngành / Khoa</th><th>Năm học</th><th>Thao tác</th></tr></thead>
              <tbody>{c_trs}</tbody>
            </table>
          </div>
        </div>"""
        return _render_admin_shell(user, tab, body_html, msg=msg, err=err, nh=cur_nh, hk=cur_hk)

    if tab == "admin_lecturers":
        conn.execute("""
            CREATE TABLE IF NOT EXISTS lecturers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lecturer_code TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE,
                phone TEXT DEFAULT '',
                department TEXT DEFAULT 'Khoa Tin học',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        kw = keyword.strip().lower()
        _ensure_lecturers_schema(conn)
        l_rows = conn.execute(
            "SELECT id, lecturer_code, full_name, email, phone, department FROM lecturers ORDER BY id ASC"
        ).fetchall()
        filtered = [
            r for r in l_rows
            if not kw or kw in f"{r['lecturer_code']} {r['full_name']} {r['department'] or ''} {r['email'] or ''}".lower()
        ]
        l_trs = ""
        for r in filtered:
            l_trs += f"""
            <tr>
              <td style="text-align:center;">{r["id"]}</td>
              <td><strong>{_esc(r["lecturer_code"])}</strong></td>
              <td>{_esc(r["full_name"])}</td>
              <td>{_esc(r["department"] or "---")}</td>
              <td>{_esc(r["phone"] or "---")}</td>
              <td>{_esc(r["email"] or "")}</td>
              <td style="text-align:center;">
                <form method="post" action="/web/admin/lecturers/delete" style="margin:0;" onsubmit="return confirm('Xóa hồ sơ giảng viên này?');">
                  <input type="hidden" name="lecturer_id" value="{r["id"]}" />
                  <button type="submit" class="btn btn-sm btn-danger-outline">Xóa</button>
                </form>
              </td>
            </tr>"""
        if not l_trs:
            l_trs = '<tr><td colspan="7" class="empty-state">Chưa có giảng viên nào. Hãy bấm Nhập Excel để thêm danh sách.</td></tr>'

        show_l_import = request.query_params.get("import_excel") == "1"
        l_import_html = """
        <div class="portal-panel" style="margin-bottom:14px; border:1px solid #15803d;">
          <div class="portal-panel-header" style="background:#15803d;">
            <span>Nhập danh sách giảng viên từ Excel (.xlsx)</span>
            <a href="/?tab=admin_lecturers" class="btn btn-sm btn-outline" style="background:#fff; color:#15803d; text-decoration:none;">Đóng &times;</a>
          </div>
          <div class="portal-panel-body">
            <p style="margin:0 0 10px 0; font-size:13px; color:#334155;">
              Thứ tự cột dòng tiêu đề: <strong>Mã GV | Họ và tên | Email | SĐT | Khoa / Bộ môn</strong>.
              <a href="/web/admin/lecturers/template" style="color:#0b5fa5; font-weight:600; text-decoration:underline;">Tải file Excel mẫu (.xlsx)</a>
            </p>
            <form method="post" action="/web/admin/lecturers/import-excel" enctype="multipart/form-data" style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
              <input type="file" name="file" accept=".xlsx" required style="padding:6px; border:1px solid #cbd5e1; border-radius:4px; background:#fff;" />
              <button type="submit" class="btn btn-sm btn-primary" style="background:#15803d; border-color:#15803d; padding:8px 16px;">Tải lên &amp; Nhập dữ liệu</button>
              <a href="/?tab=admin_lecturers" class="btn btn-sm btn-outline" style="padding:8px;text-decoration:none;">Hủy</a>
            </form>
          </div>
        </div>""" if show_l_import else ""

        body_html = f"""
        {l_import_html}
        <div class="portal-panel">
          <div class="portal-panel-header">
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
              <span>Danh sách giảng viên ({len(filtered)})</span>
              <a href="/?tab=admin_lecturers&import_excel=1" class="btn btn-sm btn-outline" style="background:#fff; color:#15803d; text-decoration:none;">&#128196; Nhập Excel</a>
              <a href="/web/admin/lecturers/export-excel" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">&#11015; Xuất Excel</a>
              <form method="post" action="/web/admin/lecturers/sync-users" style="margin:0;">
                <button type="submit" class="btn btn-sm btn-outline" style="background:#fff; color:#15803d; border-color:#15803d;">&#9889; Tự tạo TK Giảng viên</button>
              </form>
            </div>
            <form method="get" action="/" style="display:flex; gap:8px; margin:0;">
              <input type="hidden" name="tab" value="admin_lecturers" />
              <input name="keyword" value="{_esc(keyword)}" placeholder="Tìm mã GV, tên, khoa..." style="padding:4px 8px; border-radius:4px; border:1px solid #cbd5e1; font-size:12.5px;" />
              <button type="submit" class="btn btn-sm btn-outline" style="background:#fff;">Lọc</button>
            </form>
          </div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead><tr><th style="width:45px;">ID</th><th>Mã GV</th><th>Họ và tên</th><th>Khoa / Bộ môn</th><th>SĐT</th><th>Email</th><th>Thao tác</th></tr></thead>
              <tbody>{l_trs}</tbody>
            </table>
          </div>
        </div>"""
        return _render_admin_shell(user, tab, body_html, msg=msg, err=err, nh=cur_nh, hk=cur_hk)

    if tab == "admin_sections":
        _ensure_lecturers_schema(conn)
        c_rows = conn.execute("SELECT id, course_code, course_name, credits FROM courses ORDER BY course_code ASC").fetchall()
        c_opts = '<option value="">-- Chọn học phần --</option>' + "".join(f'<option value="{c["id"]}">{_esc(c["course_code"])} - {_esc(c["course_name"])}</option>' for c in c_rows)

        lec_rows = conn.execute("SELECT lecturer_code, full_name FROM lecturers ORDER BY full_name ASC").fetchall()
        lec_opts = '<option value="">-- Chọn giảng viên --</option>' + "".join(f'<option value="{_esc(l["full_name"])}">{_esc(l["full_name"])} ({_esc(l["lecturer_code"] or "")})</option>' for l in lec_rows)
        lec_input_html = (
            f'<select name="lecturer" required style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;">{lec_opts}</select>'
            if lec_rows
            else '<input name="lecturer" required placeholder="Nhập tên giảng viên" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" />'
        )

        filter_cid = request.query_params.get("course_id", "").strip()
        if filter_cid.isdigit():
            all_secs = conn.execute(
                """SELECT cs.id, cs.section_code, cs.course_id, cs.semester, cs.max_capacity, cs.enrolled_count,
                          cs.schedule, cs.room, cs.lecturer, cs.status, c.course_code, c.course_name
                   FROM class_sections cs JOIN courses c ON cs.course_id = c.id
                   WHERE cs.course_id = ?
                   ORDER BY c.course_code ASC, cs.section_code ASC""",
                (int(filter_cid),),
            ).fetchall()
        else:
            all_secs = conn.execute(
                """SELECT cs.id, cs.section_code, cs.course_id, cs.semester, cs.max_capacity, cs.enrolled_count,
                          cs.schedule, cs.room, cs.lecturer, cs.status, c.course_code, c.course_name
                   FROM class_sections cs JOIN courses c ON cs.course_id = c.id
                   ORDER BY c.course_code ASC, cs.section_code ASC"""
            ).fetchall()

        sec_trs = ""
        for r in all_secs:
            sec_trs += f"""
            <tr>
              <td><strong>{_esc(r["course_code"])}</strong> - {_esc(r["course_name"])}</td>
              <td><code>{_esc(r["section_code"])}</code></td>
              <td>{_esc(r["lecturer"] or "---")}</td>
              <td>{_esc(r["schedule"] or "---")}</td>
              <td style="text-align:center;">{_esc(r["room"] or "---")}</td>
              <td style="text-align:center;">{r["enrolled_count"]}/{r["max_capacity"]}</td>
              <td style="text-align:center;">
                <form method="post" action="/web/admin/sections/delete-one" style="margin:0;" onsubmit="return confirm('Xóa lớp học phần này?');">
                  <input type="hidden" name="section_id" value="{r["id"]}" />
                  <button type="submit" class="btn btn-sm btn-danger-outline">Xóa</button>
                </form>
              </td>
            </tr>"""
        if not sec_trs:
            sec_trs = '<tr><td colspan="7" class="empty-state">Chưa có lớp học phần nào.</td></tr>'

        f_opts = '<option value="">Tất cả học phần</option>' + "".join(
            f'<option value="{c["id"]}" {"selected" if str(c["id"]) == filter_cid else ""}>{_esc(c["course_code"])} - {_esc(c["course_name"])}</option>'
            for c in c_rows
        )

        show_sec_create = request.query_params.get("create") == "1"
        sec_create_html = f"""
        <div class="portal-panel" style="margin-bottom:14px; border:1px solid #0b5fa5;">
          <div class="portal-panel-header"><span>Mở thêm lớp học phần &amp; Phân công giảng viên / ca học</span><a href="/?tab=admin_sections" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">Đóng &times;</a></div>
          <div class="portal-panel-body">
            <form method="post" action="/web/admin/sections/add-one" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:10px; align-items:end;">
              <div style="grid-column:span 2;"><label style="font-size:12px;display:block;margin-bottom:4px;">Học phần</label><select name="course_id" required style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;">{c_opts}</select></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Giảng viên</label>{lec_input_html}</div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Thứ</label>
                <select name="day_of_week" required style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;">
                  <option value="">-- Chọn thứ --</option>
                  <option value="2">Thứ 2</option><option value="3">Thứ 3</option><option value="4">Thứ 4</option>
                  <option value="5">Thứ 5</option><option value="6">Thứ 6</option><option value="7">Thứ 7</option>
                </select>
              </div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Tiết giảng dạy</label>
                <select name="periods" required style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;">
                  <option value="">-- Chọn tiết --</option>
                  <option value="1-2">12 (Tiết 1-2)</option>
                  <option value="3-4">34 (Tiết 3-4)</option>
                  <option value="3-5">345 (Tiết 3-4-5)</option>
                  <option value="1-3">123 (Tiết 1-2-3)</option>
                  <option value="4-5">45 (Tiết 4-5)</option>
                  <option value="6-7">67 (Tiết 6-7)</option>
                  <option value="8-9">89 (Tiết 8-9)</option>
                  <option value="10-12">101112 (Tiết 10-11-12)</option>
                </select>
              </div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Phòng học</label><input name="room" required placeholder="VD: P.201" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Sĩ số tối đa</label><input type="number" name="max_capacity" min="1" max="300" placeholder="VD: 50" required style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><button type="submit" class="btn btn-sm btn-primary" style="width:100%;padding:8px;">+ Mở lớp học phần</button></div>
            </form>
          </div>
        </div>""" if show_sec_create else ""
        body_html = f"""
        {sec_create_html}
        <div class="portal-panel">
          <div class="portal-panel-header">
            <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;"><span>Danh sách lớp &amp; ca học đã mở ({len(all_secs)} lớp)</span><a href="/?tab=admin_sections&create=1" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">+ Mở lớp học phần</a></div>
            <form method="get" action="/" style="display:flex; gap:8px; margin:0;">
              <input type="hidden" name="tab" value="admin_sections" />
              <select name="course_id" style="padding:4px 8px; border-radius:4px; border:1px solid #cbd5e1; font-size:12.5px;">{f_opts}</select>
              <button type="submit" class="btn btn-sm btn-outline" style="background:#fff;">Lọc học phần</button>
            </form>
          </div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead><tr><th>Học phần</th><th style="width:115px;">Mã lớp</th><th>Giảng viên</th><th style="width:140px;">Ca / Lịch học</th><th style="width:80px; text-align:center;">Phòng</th><th style="width:80px; text-align:center;">Sĩ số</th><th style="width:75px; text-align:center;">Thao tác</th></tr></thead>
              <tbody>{sec_trs}</tbody>
            </table>
          </div>
        </div>"""
        return _render_admin_shell(user, tab, body_html, msg=msg, err=err, nh=cur_nh, hk=cur_hk)

    if tab == "admin_users":
        u_rows = conn.execute("SELECT id, username, full_name, role, student_code, is_active, locked_until FROM users ORDER BY id ASC").fetchall()
        user_trs = ""
        for u in u_rows:
            is_act = bool(u["is_active"]) and not u["locked_until"]
            st_badge = '<span style="color:#15803d;font-weight:600;">Hoạt động</span>' if is_act else '<span style="color:#b91c1c;font-weight:600;">Đang khóa</span>'
            toggle_lbl = "Khóa" if bool(u["is_active"]) else "Mở khóa"
            user_trs += f"""
            <tr>
              <td style="text-align:center;">{u["id"]}</td>
              <td><strong>{_esc(u["username"])}</strong></td>
              <td>{_esc(u["full_name"] or "")}</td>
              <td style="text-align:center;"><code>{_esc(u["role"])}</code></td>
              <td style="text-align:center;">{_esc(u["student_code"] or "---")}</td>
              <td style="text-align:center;">{st_badge}</td>
              <td style="display:flex; gap:6px; justify-content:center;">
                <form method="post" action="/web/admin/users/toggle" style="margin:0;"><input type="hidden" name="user_id" value="{u["id"]}" /><button type="submit" class="btn btn-sm btn-outline">{toggle_lbl}</button></form>
                <a href="/?tab=admin_users&edit_id={u["id"]}" class="btn btn-sm btn-outline" style="text-decoration:none;">Sửa</a>
                <form method="post" action="/web/admin/users/reset-pw" style="margin:0;"><input type="hidden" name="user_id" value="{u["id"]}" /><button type="submit" class="btn btn-sm btn-outline">Reset MK</button></form>
                <form method="post" action="/web/admin/users/delete" style="margin:0;" onsubmit="return confirm('Xóa tài khoản này?');"><input type="hidden" name="user_id" value="{u["id"]}" /><button type="submit" class="btn btn-sm btn-danger-outline">Xóa</button></form>
              </td>
            </tr>"""
        edit_id = request.query_params.get("edit_id", "")
        edit_form_html = ""
        if edit_id.isdigit():
            eu = conn.execute("SELECT id, username, full_name, role, student_code FROM users WHERE id = ?", (int(edit_id),)).fetchone()
            if eu:
                cur_r = str(eu["role"] or "STUDENT").upper()
                edit_form_html = f"""
        <div class="portal-panel" style="margin-bottom:14px; border:1px solid #0b5fa5;">
          <div class="portal-panel-header">Chỉnh sửa tài khoản #{eu["id"]} ({_esc(eu["username"])})</div>
          <div class="portal-panel-body">
            <form method="post" action="/web/admin/users/update" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:10px; align-items:end;">
              <input type="hidden" name="user_id" value="{eu["id"]}" />
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Tên đăng nhập</label><input name="username" required value="{_esc(eu["username"])}" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Họ và tên</label><input name="full_name" required value="{_esc(eu["full_name"] or "")}" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Vai trò</label>
                <select name="role" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;">
                  <option value="STUDENT" {"selected" if cur_r == "STUDENT" else ""}>STUDENT (Sinh viên)</option>
                  <option value="LECTURER" {"selected" if cur_r == "LECTURER" else ""}>LECTURER (Giảng viên)</option>
                  <option value="ADMIN" {"selected" if cur_r == "ADMIN" else ""}>ADMIN (Quản trị)</option>
                </select>
              </div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Mã SV (nếu có)</label><input name="student_code" value="{_esc(eu["student_code"] or "")}" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Mật khẩu mới (bỏ trống nếu giữ nguyên)</label><input name="new_password" type="password" placeholder="Để trống nếu không đổi" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div style="display:flex; gap:6px;">
                <button type="submit" class="btn btn-sm btn-primary" style="flex:1;padding:8px;">Lưu sửa</button>
                <a href="/?tab=admin_users" class="btn btn-sm btn-outline" style="padding:8px;text-decoration:none;">Hủy</a>
              </div>
            </form>
          </div>
        </div>"""
        show_create = request.query_params.get("create") == "1"
        create_form_html = """
        <div class="portal-panel" style="margin-bottom:14px; border:1px solid #0b5fa5;">
          <div class="portal-panel-header">
            <span>Tạo tài khoản mới</span>
            <a href="/?tab=admin_users" class="btn btn-sm btn-outline" style="background:#fff; text-decoration:none;">Đóng &times;</a>
          </div>
          <div class="portal-panel-body">
            <form method="post" action="/web/admin/users/create" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:10px; align-items:end;">
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Tên đăng nhập</label><input name="username" required placeholder="VD: gv01" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Mật khẩu</label><input name="password" type="password" required placeholder="Tối thiểu 6 ký tự" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Họ và tên</label><input name="full_name" required placeholder="Nguyễn Văn B" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Vai trò</label>
                <select name="role" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;">
                  <option value="STUDENT">STUDENT (Sinh viên)</option>
                  <option value="LECTURER">LECTURER (Giảng viên)</option>
                  <option value="ADMIN">ADMIN (Quản trị)</option>
                </select>
              </div>
              <div><label style="font-size:12px;display:block;margin-bottom:4px;">Mã SV (nếu có)</label><input name="student_code" placeholder="VD: 25S102001" style="width:100%;padding:6px 8px;border:1px solid #cbd5e1;border-radius:4px;" /></div>
              <div style="display:flex; gap:6px;">
                <button type="submit" class="btn btn-sm btn-primary" style="flex:1;padding:8px;">Tạo tài khoản</button>
                <a href="/?tab=admin_users" class="btn btn-sm btn-outline" style="padding:8px;text-decoration:none;">Hủy</a>
              </div>
            </form>
          </div>
        </div>""" if show_create else ""
        body_html = f"""
        {edit_form_html}
        {create_form_html}
        <div class="portal-panel">
          <div class="portal-panel-header"><span>Danh sách tài khoản hệ thống ({len(u_rows)})</span><div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;"><form method="post" action="/web/admin/users/sync-students" style="margin:0;"><button type="submit" class="btn btn-sm btn-outline" style="background:#fff; color:#15803d; border-color:#15803d;">&#9889; Tự tạo TK từ DS Sinh viên</button></form><a href="/?tab=admin_users&create=1" class="btn btn-sm btn-outline" style="background:#fff; color:#0b5fa5; text-decoration:none;">+ Tạo tài khoản mới</a></div></div>
          <div class="portal-panel-body" style="padding:0;">
            <table class="data-table" style="width:100%; border-collapse:collapse;">
              <thead><tr><th style="width:50px;">ID</th><th>Tên đăng nhập</th><th>Họ và tên</th><th>Vai trò</th><th>Mã SV</th><th>Trạng thái</th><th>Thao tác</th></tr></thead>
              <tbody>{user_trs}</tbody>
            </table>
          </div>
        </div>"""
        return _render_admin_shell(user, tab, body_html, msg=msg, err=err, nh=cur_nh, hk=cur_hk)

    tile_css = "display:flex; flex-direction:column; align-items:center; justify-content:center; padding:12px 6px; border:1px solid #cbd5e1; border-radius:8px; background:#f8fafc; text-decoration:none; color:#0f172a; font-size:12px; font-weight:600; text-align:center;"
    ico_css = "display:inline-flex; align-items:center; justify-content:center; width:42px; height:42px; border-radius:8px; background:#0b5fa5; color:#fff; font-size:18px; margin-bottom:6px;"
    dash_html = f"""
    <div class="portal-panel">
      <div class="portal-panel-header center">Bảng điều khiển Quản trị viên (Admin)</div>
      <div class="portal-panel-body">
        <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(125px, 140px)); gap:12px;">
          <a href="/?tab=admin" style="{tile_css}"><span style="{ico_css}">&#9881;</span>Lớp học phần</a>
          <a href="/?tab=report" style="{tile_css}"><span style="{ico_css}">&#128202;</span>Báo cáo &amp; Thống kê</a>
          <a href="/?tab=admin_users" style="{tile_css}"><span style="{ico_css}">&#128101;</span>Quản lý Tài khoản</a>
          <a href="/?tab=admin_students" style="{tile_css}"><span style="{ico_css}">&#127891;</span>Quản lý Sinh viên</a>
          <a href="/?tab=admin_lecturers" style="{tile_css}"><span style="{ico_css}">&#128104;&#8205;&#127979;</span>Quản lý Giảng viên</a>
          <a href="/?tab=admin_courses" style="{tile_css}"><span style="{ico_css}">&#128218;</span>Quản lý Học phần</a>
          <a href="/?tab=admin_notices" style="{tile_css}"><span style="{ico_css}">&#128226;</span>Thông báo hệ thống</a>
          <a href="/?tab=admin_tuition" style="{tile_css}"><span style="{ico_css}">&#128176;</span>Quản lý Học phí</a>
          <a href="/?tab=admin_exams" style="{tile_css}"><span style="{ico_css}">&#128198;</span>Quản lý Lịch thi</a>
        </div>
      </div>
    </div>"""
    return _render_admin_shell(user, "dashboard", dash_html, msg=msg, err=err, nh=cur_nh, hk=cur_hk)


@router.post("/web/admin/users/create")
def admin_create_user(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(...),
    role: str = Form("STUDENT"),
    student_code: str = Form(""),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_users&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    try:
        u = AuthService(conn).register_user(
            username=username.strip(), password=password, full_name=full_name.strip(),
            role=role.strip().upper(), student_code=student_code.strip().upper() or None,
        )
        return RedirectResponse("/?tab=admin_users&msg=" + quote_plus(f"Đã tạo tài khoản {u['username']}."), status_code=303)
    except Exception as exc:
        return RedirectResponse("/?tab=admin_users&err=" + quote_plus(str(exc)), status_code=303)


@router.post("/web/admin/users/toggle")
def admin_toggle_user(request: Request, user_id: int = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_users&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    row = conn.execute("SELECT is_active FROM users WHERE id = ?", (user_id,)).fetchone()
    if row:
        conn.execute("UPDATE users SET is_active = ?, failed_attempts = 0, locked_until = NULL WHERE id = ?", (0 if row[0] else 1, user_id))
        conn.commit()
    return RedirectResponse("/?tab=admin_users&msg=" + quote_plus("Đã cập nhật trạng thái tài khoản."), status_code=303)


@router.post("/web/admin/users/reset-pw")
def admin_reset_pw(request: Request, user_id: int = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_users&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("UPDATE users SET password_hash = ?, failed_attempts = 0, locked_until = NULL WHERE id = ?", (hash_password("123456"), user_id))
    conn.commit()
    return RedirectResponse("/?tab=admin_users&msg=" + quote_plus("Đã đặt lại mật khẩu thành 123456."), status_code=303)


@router.post("/web/admin/students/create")
def admin_create_student(
    request: Request,
    student_code: str = Form(...),
    full_name: str = Form(...),
    email: str = Form(""),
    class_group: str = Form(""),
    major: str = Form("Sư phạm Tin học"),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_students&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    code = student_code.strip().upper()
    mail = email.strip() or f"{code.lower()}@student.edu.vn"
    yr = (26 - int(code[:2]) + 1) if code[:2].isdigit() else 1
    try:
        conn.execute(
            "INSERT INTO students (student_code, full_name, email, class_group, academic_year, major) VALUES (?, ?, ?, ?, ?, ?)",
            (code, full_name.strip(), mail, class_group.strip(), yr, major.strip() or "Sư phạm Tin học"),
        )
        conn.commit()
        return RedirectResponse("/?tab=admin_students&msg=" + quote_plus(f"Đã thêm sinh viên {code}."), status_code=303)
    except Exception as exc:
        return RedirectResponse("/?tab=admin_students&err=" + quote_plus(str(exc)), status_code=303)


@router.post("/web/admin/students/delete")
def admin_delete_student(request: Request, student_id: int = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_students&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    try:
        conn.execute("UPDATE users SET student_id = NULL WHERE student_id = ?", (student_id,))
        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
        conn.commit()
        return RedirectResponse("/?tab=admin_students&msg=" + quote_plus("Đã xóa hồ sơ sinh viên."), status_code=303)
    except Exception as exc:
        return RedirectResponse("/?tab=admin_students&err=" + quote_plus("Không thể xóa (sinh viên đã có dữ liệu đăng ký/điểm): " + str(exc)), status_code=303)


@router.post("/web/admin/notices/create")
def admin_create_notice(request: Request, title: str = Form(...), content: str = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_notices&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("CREATE TABLE IF NOT EXISTS system_notices (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, content TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("INSERT INTO system_notices (title, content, is_active) VALUES (?, ?, 1)", (title.strip(), content.strip()))
    conn.commit()
    return RedirectResponse("/?tab=admin_notices&msg=" + quote_plus("Đã đăng thông báo mới."), status_code=303)


@router.post("/web/admin/notices/toggle")
def admin_toggle_notice(request: Request, notice_id: int = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_notices&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    row = conn.execute("SELECT is_active FROM system_notices WHERE id = ?", (notice_id,)).fetchone()
    if row:
        conn.execute("UPDATE system_notices SET is_active = ? WHERE id = ?", (0 if row[0] else 1, notice_id))
        conn.commit()
    return RedirectResponse("/?tab=admin_notices&msg=" + quote_plus("Đã cập nhật trạng thái thông báo."), status_code=303)


@router.post("/web/admin/notices/delete")
def admin_delete_notice(request: Request, notice_id: int = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_notices&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("DELETE FROM system_notices WHERE id = ?", (notice_id,))
    conn.commit()
    return RedirectResponse("/?tab=admin_notices&msg=" + quote_plus("Đã xóa thông báo."), status_code=303)


@router.post("/web/admin/config/save")
def admin_save_config(
    request: Request,
    tuition_per_credit: str = Form("500000"),
    pedagogy_discount_pct: str = Form("100"),
    exam_start_date: str = Form("15/06/2026"),
    exam_note: str = Form(""),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_config&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("CREATE TABLE IF NOT EXISTS system_config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    for k, v in (
        ("tuition_per_credit", tuition_per_credit.strip()),
        ("pedagogy_discount_pct", pedagogy_discount_pct.strip()),
        ("exam_start_date", exam_start_date.strip()),
        ("exam_note", exam_note.strip()),
    ):
        conn.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)", (k, v))
    conn.commit()
    return RedirectResponse("/?tab=admin_config&msg=" + quote_plus("Đã lưu cấu hình Học phí & Lịch thi."), status_code=303)


@router.post("/web/admin/users/delete")
def admin_delete_user(request: Request, user_id: int = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    me = _require_admin_cookie(request)
    if not me:
        return RedirectResponse("/?tab=admin_users&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    if int(me.get("sub", me.get("id", 0))) == user_id:
        return RedirectResponse("/?tab=admin_users&err=" + quote_plus("Không thể tự xóa tài khoản đang đăng nhập."), status_code=303)
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    return RedirectResponse("/?tab=admin_users&msg=" + quote_plus("Đã xóa tài khoản."), status_code=303)


@router.post("/web/admin/users/update")
def admin_update_user(
    request: Request,
    user_id: int = Form(...),
    username: str = Form(...),
    full_name: str = Form(...),
    role: str = Form("STUDENT"),
    student_code: str = Form(""),
    new_password: str = Form(""),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_users&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    uname = username.strip()
    fname = full_name.strip()
    r_up = role.strip().upper()
    scode = student_code.strip().upper() or None
    try:
        if new_password.strip():
            if len(new_password.strip()) < 6:
                return RedirectResponse(f"/?tab=admin_users&edit_id={user_id}&err=" + quote_plus("Mật khẩu mới phải từ 6 ký tự trở lên."), status_code=303)
            conn.execute(
                "UPDATE users SET username=?, full_name=?, role=?, student_code=?, password_hash=?, failed_attempts=0, locked_until=NULL WHERE id=?",
                (uname, fname, r_up, scode, hash_password(new_password.strip()), user_id),
            )
        else:
            conn.execute(
                "UPDATE users SET username=?, full_name=?, role=?, student_code=? WHERE id=?",
                (uname, fname, r_up, scode, user_id),
            )
        conn.commit()
        return RedirectResponse("/?tab=admin_users&msg=" + quote_plus(f"Đã cập nhật tài khoản {uname}."), status_code=303)
    except Exception as exc:
        return RedirectResponse(f"/?tab=admin_users&edit_id={user_id}&err=" + quote_plus(str(exc)), status_code=303)


@router.post("/web/login")
def admin_web_login(username: str = Form(...), password: str = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    try:
        user = AuthService(conn).authenticate(username, password)
        if str(user.get("role", "")).upper() != "ADMIN":
            return RedirectResponse("/?err=" + quote_plus("Tài khoản sinh viên vui lòng đăng nhập ở Cổng Sinh viên (8002)."), status_code=303)
        token = issue_token(user)
    except Exception as exc:
        return RedirectResponse("/?err=" + quote_plus(str(exc)), status_code=303)
    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(ADMIN_COOKIE_NAME, token, max_age=300, httponly=True, samesite="lax")
    return resp


@router.post("/web/logout")
def admin_web_logout():
    resp = RedirectResponse("/?msg=" + quote_plus("Đã đăng xuất."), status_code=303)
    resp.delete_cookie(ADMIN_COOKIE_NAME)
    return resp


@router.get("/web/admin/students/template")
def admin_students_template(request: Request):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_students&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    import io
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "SinhVien"
    ws.append(["Mã SV", "Họ và tên", "Email", "Lớp", "Ngành"])
    ws.append(["25S102002", "Trần Thị Minh", "25s102002@student.edu.vn", "25S102", "Sư phạm Tin học"])
    ws.append(["26S101001", "Lê Văn An", "26s101001@student.edu.vn", "26S101", "Sư phạm Tin học"])
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="mau_sinh_vien.xlsx"'},
    )


@router.post("/web/admin/students/import-excel")
async def admin_import_students_excel(
    request: Request,
    file: UploadFile = File(...),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_students&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    if not (file.filename or "").lower().endswith(".xlsx"):
        return RedirectResponse("/?tab=admin_students&import_excel=1&err=" + quote_plus("Vui lòng chọn file Excel (.xlsx)."), status_code=303)
    try:
        import io
        from openpyxl import load_workbook
        raw = await file.read()
        wb = load_workbook(io.BytesIO(raw), data_only=True)
        ws = wb.active
        added = 0
        skipped = 0
        for row_idx, row in enumerate(ws.iter_rows(values_only=True), 1):
            if not row or not row[0]:
                continue
            code = str(row[0]).strip().upper()
            if row_idx == 1 and any(k in code.lower() for k in ("mã", "ma ", "code", "student")):
                continue
            name = str(row[1]).strip() if len(row) > 1 and row[1] else ""
            if not name:
                skipped += 1
                continue
            mail = str(row[2]).strip() if len(row) > 2 and row[2] else f"{code.lower()}@student.edu.vn"
            cls = str(row[3]).strip() if len(row) > 3 and row[3] else ""
            maj = str(row[4]).strip() if len(row) > 4 and row[4] else "Sư phạm Tin học"
            yr = (26 - int(code[:2]) + 1) if code[:2].isdigit() else 1
            if conn.execute("SELECT 1 FROM students WHERE student_code = ? OR LOWER(email) = LOWER(?)", (code, mail)).fetchone():
                skipped += 1
                continue
            try:
                conn.execute(
                    "INSERT INTO students (student_code, full_name, email, class_group, academic_year, major) VALUES (?, ?, ?, ?, ?, ?)",
                    (code, name, mail, cls, yr, maj),
                )
                added += 1
            except sqlite3.IntegrityError:
                skipped += 1
        conn.commit()
        return RedirectResponse(
            "/?tab=admin_students&msg=" + quote_plus(f"Đã nhập thành công {added} sinh viên (bỏ qua {skipped} dòng trùng/thiếu)."),
            status_code=303,
        )
    except Exception as exc:
        return RedirectResponse("/?tab=admin_students&import_excel=1&err=" + quote_plus("Lỗi đọc file Excel: " + str(exc)), status_code=303)


@router.post("/web/admin/users/sync-students")
def admin_sync_student_users(request: Request, conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_users&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    students = conn.execute("SELECT id, student_code, full_name FROM students ORDER BY id ASC").fetchall()
    default_hash = hash_password("123456")
    created = 0
    skipped = 0
    for st in students:
        sid = st["id"]
        code = str(st["student_code"] or "").strip().upper()
        uname = code.lower()
        name = str(st["full_name"] or "").strip() or code
        if not code:
            skipped += 1
            continue
        exists = conn.execute(
            "SELECT 1 FROM users WHERE student_id = ? OR LOWER(username) = ? OR UPPER(COALESCE(student_code, '')) = ?",
            (sid, uname, code),
        ).fetchone()
        if exists:
            skipped += 1
            continue
        try:
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, student_code, student_id, is_active, failed_attempts) VALUES (?, ?, 'STUDENT', ?, ?, ?, 1, 0)",
                (uname, default_hash, name, code, sid),
            )
            created += 1
        except sqlite3.IntegrityError:
            skipped += 1
    conn.commit()
    return RedirectResponse(
        "/?tab=admin_users&msg=" + quote_plus(f"Đã tạo tự động {created} tài khoản sinh viên (MK mặc định: 123456), bỏ qua {skipped} SV đã có TK."),
        status_code=303,
    )



@router.post("/web/admin/tuition/course-save")
def admin_save_course_tuition(
    request: Request,
    course_id: int = Form(...),
    fee_per_credit: int = Form(...),
    department: str = Form(""),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_tuition&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    c_cols = {r[1] for r in conn.execute("PRAGMA table_info(courses)")}
    if "fee_per_credit" not in c_cols:
        conn.execute("ALTER TABLE courses ADD COLUMN fee_per_credit INTEGER")
    conn.execute("UPDATE courses SET fee_per_credit = ? WHERE id = ?", (max(0, fee_per_credit), course_id))
    conn.commit()
    dept_q = f"&department={quote_plus(department)}" if department else ""
    return RedirectResponse(f"/?tab=admin_tuition{dept_q}&msg=" + quote_plus("Đã cập nhật đơn giá học phí cho môn học."), status_code=303)


@router.post("/web/admin/tuition/major-save")
def admin_save_major_tuition(
    request: Request,
    department: str = Form(...),
    base_fee_year1: int = Form(450000),
    annual_increase_pct: float = Form(10.0),
    discount_pct: int = Form(0),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_tuition&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS major_tuition (
            department TEXT PRIMARY KEY,
            base_fee_year1 INTEGER NOT NULL DEFAULT 450000,
            annual_increase_pct REAL NOT NULL DEFAULT 10.0,
            discount_pct INTEGER NOT NULL DEFAULT 0
        )
    """)
    dept = department.strip()
    if dept:
        conn.execute(
            "INSERT OR REPLACE INTO major_tuition (department, base_fee_year1, annual_increase_pct, discount_pct) VALUES (?, ?, ?, ?)",
            (dept, max(0, base_fee_year1), max(0.0, annual_increase_pct), max(0, min(100, discount_pct))),
        )
        conn.commit()
    return RedirectResponse("/?tab=admin_tuition&msg=" + quote_plus(f"Đã lưu mức học phí cho ngành {dept}."), status_code=303)


@router.post("/web/admin/tuition/major-delete")
def admin_delete_major_tuition(request: Request, department: str = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_tuition&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("DELETE FROM major_tuition WHERE department = ?", (department,))
    conn.commit()
    return RedirectResponse("/?tab=admin_tuition&msg=" + quote_plus(f"Đã xóa ngành {department}."), status_code=303)


@router.post("/web/admin/tuition/year-save")
def admin_save_tuition_year(
    request: Request,
    academic_year: str = Form(...),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_tuition&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("CREATE TABLE IF NOT EXISTS system_config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    yr = academic_year.strip() or "2026-2027"
    conn.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('tuition_academic_year', ?)", (yr,))
    conn.commit()
    return RedirectResponse("/?tab=admin_tuition&msg=" + quote_plus(f"Đã cập nhật niên khóa áp dụng: {yr}."), status_code=303)


@router.post("/web/admin/courses/create")
def admin_create_course(
    request: Request,
    course_code: str = Form(...),
    course_name: str = Form(...),
    credits: int = Form(...),
    department: str = Form("Khoa Tin học"),
    study_year: int = Form(1),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_courses&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    try:
        conn.execute(
            "INSERT INTO courses (course_code, course_name, credits, department, study_year) VALUES (?, ?, ?, ?, ?)",
            (course_code.strip().upper(), course_name.strip(), credits, department.strip() or "Khoa Tin học", study_year),
        )
        conn.commit()
        return RedirectResponse("/?tab=admin_courses&msg=" + quote_plus(f"Đã thêm học phần {course_code.strip().upper()}."), status_code=303)
    except Exception as exc:
        return RedirectResponse("/?tab=admin_courses&create=1&err=" + quote_plus(str(exc)), status_code=303)


@router.post("/web/admin/courses/delete")
def admin_delete_course(request: Request, course_id: int = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_courses&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    try:
        conn.execute("DELETE FROM courses WHERE id = ?", (course_id,))
        conn.commit()
        return RedirectResponse("/?tab=admin_courses&msg=" + quote_plus("Đã xóa học phần."), status_code=303)
    except Exception as exc:
        return RedirectResponse("/?tab=admin_courses&err=" + quote_plus("Không thể xóa (học phần đang có lớp học phần): " + str(exc)), status_code=303)


@router.get("/web/admin/courses/template")
def admin_courses_template(request: Request):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_courses&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    import io
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "HocPhan"
    ws.append(["Mã HP", "Tên học phần", "Số TC", "Ngành / Khoa", "Năm học"])
    ws.append(["INF04901", "Lập trình Python nâng cao", 3, "Sư phạm Tin học", 2])
    ws.append(["MAT01101", "Giải tích 1", 3, "Sư phạm Toán", 1])
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="mau_hoc_phan.xlsx"'},
    )


@router.post("/web/admin/courses/import-excel")
async def admin_import_courses_excel(
    request: Request,
    file: UploadFile = File(...),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_courses&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    if not (file.filename or "").lower().endswith(".xlsx"):
        return RedirectResponse("/?tab=admin_courses&import_excel=1&err=" + quote_plus("Vui lòng chọn file Excel (.xlsx)."), status_code=303)
    try:
        import io
        from openpyxl import load_workbook
        cols_c = {r[1] for r in conn.execute("PRAGMA table_info(courses)")}
        if "study_year" not in cols_c:
            conn.execute("ALTER TABLE courses ADD COLUMN study_year INTEGER NOT NULL DEFAULT 1")
        raw = await file.read()
        wb = load_workbook(io.BytesIO(raw), data_only=True)
        ws = wb.active
        added = 0
        skipped = 0
        for row_idx, row in enumerate(ws.iter_rows(values_only=True), 1):
            if not row or not row[0]:
                continue
            code = str(row[0]).strip().upper()
            if row_idx == 1 and any(k in code.lower() for k in ("mã", "ma ", "code", "course")):
                continue
            name = str(row[1]).strip() if len(row) > 1 and row[1] else ""
            if not name:
                skipped += 1
                continue
            try:
                credits = int(row[2]) if len(row) > 2 and row[2] is not None else 3
            except Exception:
                credits = 3
            dept = str(row[3]).strip() if len(row) > 3 and row[3] else "Sư phạm Tin học"
            try:
                yr = int(row[4]) if len(row) > 4 and row[4] is not None else 1
            except Exception:
                yr = 1
            yr = max(1, min(4, yr))
            if conn.execute("SELECT 1 FROM courses WHERE UPPER(course_code) = ?", (code,)).fetchone():
                skipped += 1
                continue
            try:
                conn.execute(
                    "INSERT INTO courses (course_code, course_name, credits, department, study_year) VALUES (?, ?, ?, ?, ?)",
                    (code, name, credits, dept, yr),
                )
                added += 1
            except sqlite3.IntegrityError:
                skipped += 1
        conn.commit()
        return RedirectResponse(
            "/?tab=admin_courses&msg=" + quote_plus(f"Đã nhập thành công {added} học phần (bỏ qua {skipped} dòng trùng/thiếu)."),
            status_code=303,
        )
    except Exception as exc:
        return RedirectResponse("/?tab=admin_courses&import_excel=1&err=" + quote_plus("Lỗi đọc file Excel: " + str(exc)), status_code=303)


@router.get("/web/admin/courses/export-excel")
def admin_export_courses_excel(request: Request, conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_courses&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    import io
    from openpyxl import Workbook
    c_rows = conn.execute(
        "SELECT course_code, course_name, credits, department, study_year FROM courses ORDER BY study_year ASC, course_code ASC"
    ).fetchall()
    wb = Workbook()
    ws = wb.active
    ws.title = "HocPhan"
    ws.append(["Mã HP", "Tên học phần", "Số TC", "Ngành / Khoa", "Năm học"])
    for r in c_rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="danh_sach_hoc_phan.xlsx"'},
    )


@router.get("/web/admin/students/export-excel")
def admin_export_students_excel(request: Request, conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_students&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    import io
    from openpyxl import Workbook
    st_rows = conn.execute(
        "SELECT student_code, full_name, email, class_group, major FROM students ORDER BY id ASC"
    ).fetchall()
    wb = Workbook()
    ws = wb.active
    ws.title = "SinhVien"
    ws.append(["Mã SV", "Họ và tên", "Email", "Lớp", "Ngành"])
    for r in st_rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="danh_sach_sinh_vien.xlsx"'},
    )


@router.get("/web/admin/lecturers/template")
def admin_lecturers_template(request: Request):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_lecturers&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    import io
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "GiangVien"
    ws.append(["Mã GV", "Họ và tên", "Email", "SĐT", "Khoa / Bộ môn"])
    ws.append(["GV001", "Nguyễn Văn Giảng", "gv001@edu.vn", "0901234567", "Sư phạm Tin học"])
    ws.append(["GV002", "Trần Thị Minh", "gv002@edu.vn", "0912345678", "Sư phạm Toán"])
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="mau_giang_vien.xlsx"'},
    )


@router.get("/web/admin/lecturers/export-excel")
def admin_export_lecturers_excel(request: Request, conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_lecturers&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    import io
    from openpyxl import Workbook
    conn.execute("CREATE TABLE IF NOT EXISTS lecturers (id INTEGER PRIMARY KEY AUTOINCREMENT, lecturer_code TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL, email TEXT UNIQUE, phone TEXT DEFAULT '', department TEXT DEFAULT 'Khoa Tin học', created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    rows = conn.execute("SELECT lecturer_code, full_name, email, phone, department FROM lecturers ORDER BY id ASC").fetchall()
    wb = Workbook()
    ws = wb.active
    ws.title = "GiangVien"
    ws.append(["Mã GV", "Họ và tên", "Email", "SĐT", "Khoa / Bộ môn"])
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="danh_sach_giang_vien.xlsx"'},
    )


@router.post("/web/admin/lecturers/import-excel")
async def admin_import_lecturers_excel(
    request: Request,
    file: UploadFile = File(...),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_lecturers&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    if not (file.filename or "").lower().endswith(".xlsx"):
        return RedirectResponse("/?tab=admin_lecturers&import_excel=1&err=" + quote_plus("Vui lòng chọn file Excel (.xlsx)."), status_code=303)
    try:
        import io
        from openpyxl import load_workbook
        conn.execute("CREATE TABLE IF NOT EXISTS lecturers (id INTEGER PRIMARY KEY AUTOINCREMENT, lecturer_code TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL, email TEXT UNIQUE, phone TEXT DEFAULT '', department TEXT DEFAULT 'Khoa Tin học', created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        raw = await file.read()
        wb = load_workbook(io.BytesIO(raw), data_only=True)
        ws = wb.active
        added = 0
        skipped = 0
        for row_idx, row in enumerate(ws.iter_rows(values_only=True), 1):
            if not row or not row[0]:
                continue
            code = str(row[0]).strip().upper()
            if row_idx == 1 and any(k in code.lower() for k in ("mã", "ma ", "code", "lecturer")):
                continue
            name = str(row[1]).strip() if len(row) > 1 and row[1] else ""
            if not name:
                skipped += 1
                continue
            mail = str(row[2]).strip() if len(row) > 2 and row[2] else f"{code.lower()}@edu.vn"
            phone = str(row[3]).strip() if len(row) > 3 and row[3] else ""
            dept = str(row[4]).strip() if len(row) > 4 and row[4] else "Sư phạm Tin học"
            if conn.execute("SELECT 1 FROM lecturers WHERE lecturer_code = ? OR LOWER(email) = LOWER(?)", (code, mail)).fetchone():
                skipped += 1
                continue
            try:
                conn.execute(
                    "INSERT INTO lecturers (lecturer_code, full_name, email, phone, department) VALUES (?, ?, ?, ?, ?)",
                    (code, name, mail, phone, dept),
                )
                added += 1
            except sqlite3.IntegrityError:
                skipped += 1
        conn.commit()
        return RedirectResponse(
            "/?tab=admin_lecturers&msg=" + quote_plus(f"Đã nhập thành công {added} giảng viên (bỏ qua {skipped} dòng trùng/thiếu)."),
            status_code=303,
        )
    except Exception as exc:
        return RedirectResponse("/?tab=admin_lecturers&import_excel=1&err=" + quote_plus("Lỗi đọc file Excel: " + str(exc)), status_code=303)


@router.post("/web/admin/lecturers/sync-users")
def admin_sync_lecturer_users(request: Request, conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_lecturers&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("CREATE TABLE IF NOT EXISTS lecturers (id INTEGER PRIMARY KEY AUTOINCREMENT, lecturer_code TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL, email TEXT UNIQUE, phone TEXT DEFAULT '', department TEXT DEFAULT 'Khoa Tin học', created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    rows = conn.execute("SELECT lecturer_code, full_name FROM lecturers ORDER BY id ASC").fetchall()
    default_hash = hash_password("123456")
    created = 0
    skipped = 0
    for r in rows:
        code = str(r["lecturer_code"] or "").strip().upper()
        uname = code.lower()
        name = str(r["full_name"] or "").strip() or code
        if conn.execute("SELECT 1 FROM users WHERE LOWER(username) = ?", (uname,)).fetchone():
            skipped += 1
            continue
        try:
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, is_active, failed_attempts) VALUES (?, ?, 'LECTURER', ?, 1, 0)",
                (uname, default_hash, name),
            )
            created += 1
        except sqlite3.IntegrityError:
            skipped += 1
    conn.commit()
    return RedirectResponse(
        "/?tab=admin_lecturers&msg=" + quote_plus(f"Đã tạo tự động {created} tài khoản giảng viên (MK mặc định: 123456), bỏ qua {skipped} GV đã có TK."),
        status_code=303,
    )


@router.post("/web/admin/lecturers/delete")
def admin_delete_lecturer(request: Request, lecturer_id: int = Form(...), conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_lecturers&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("DELETE FROM lecturers WHERE id = ?", (lecturer_id,))
    conn.commit()
    return RedirectResponse("/?tab=admin_lecturers&msg=" + quote_plus("Đã xóa hồ sơ giảng viên."), status_code=303)


@router.post("/web/admin/sections/add-one")
def admin_add_one_section(
    request: Request,
    course_id: int = Form(...),
    lecturer: str = Form(...),
    day_of_week: int = Form(2),
    periods: str = Form("1-3"),
    room: str = Form("P.201"),
    max_capacity: int = Form(50),
    section_code: str = Form(""),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_sections&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    c = conn.execute("SELECT course_code FROM courses WHERE id = ?", (course_id,)).fetchone()
    if not c:
        return RedirectResponse("/?tab=admin_sections&err=" + quote_plus("Không tìm thấy học phần."), status_code=303)

    code = section_code.strip().upper()
    if not code:
        cnt = conn.execute("SELECT COUNT(*) FROM class_sections WHERE course_id = ?", (course_id,)).fetchone()[0] + 1
        code = f"{c['course_code']}-{cnt:02d}"
        while conn.execute("SELECT 1 FROM class_sections WHERE section_code = ?", (code,)).fetchone():
            cnt += 1
            code = f"{c['course_code']}-{cnt:02d}"

    parts = periods.split("-")
    start_p = int(parts[0]) if len(parts) == 2 and parts[0].isdigit() else 1
    end_p = min(start_p + 2, int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else 3)
    mask = "".join(str(i % 10) if start_p <= i <= end_p else "-" for i in range(1, 13))
    schedule = f"Thứ {day_of_week}, {mask}"

    try:
        conn.execute(
            """INSERT INTO class_sections (
                   section_code, course_id, semester, max_capacity, enrolled_count,
                   day_of_week, start_period, end_period, schedule, room, lecturer, status
               ) VALUES (?, ?, '2026-1', ?, 0, ?, ?, ?, ?, ?, ?, 'OPEN')""",
            (code, course_id, max(1, max_capacity), day_of_week, start_p, end_p, schedule, room.strip(), lecturer.strip()),
        )
        conn.commit()
        return RedirectResponse(f"/?tab=admin_sections&course_id={course_id}&msg=" + quote_plus(f"Đã mở lớp {code} ({schedule}) - GV: {lecturer.strip()}."), status_code=303)
    except sqlite3.IntegrityError:
        return RedirectResponse("/?tab=admin_sections&err=" + quote_plus(f"Mã lớp {code} đã tồn tại. Hãy nhập mã khác (VD: {c['course_code']}-{code}) hoặc để trống để tự tạo."), status_code=303)
    except Exception as exc:
        return RedirectResponse("/?tab=admin_sections&err=" + quote_plus(str(exc)), status_code=303)


@router.post("/web/admin/sections/delete-one")
def admin_delete_one_section(
    request: Request,
    section_id: int = Form(...),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_sections&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    try:
        conn.execute("DELETE FROM class_sections WHERE id = ?", (section_id,))
        conn.commit()
        return RedirectResponse("/?tab=admin_sections&msg=" + quote_plus("Đã xóa lớp học phần."), status_code=303)
    except Exception as exc:
        return RedirectResponse("/?tab=admin_sections&err=" + quote_plus("Không thể xóa (lớp đã có sinh viên đăng ký): " + str(exc)), status_code=303)


@router.post("/web/admin/tuition/save")
def admin_save_tuition(
    request: Request,
    tuition_per_credit: str = Form("500000"),
    pedagogy_discount_pct: str = Form("100"),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_tuition&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("CREATE TABLE IF NOT EXISTS system_config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    for k, v in (
        ("tuition_per_credit", tuition_per_credit.strip()),
        ("pedagogy_discount_pct", pedagogy_discount_pct.strip()),
    ):
        conn.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)", (k, v))
    conn.commit()
    return RedirectResponse("/?tab=admin_tuition&msg=" + quote_plus("Đã lưu cấu hình học phí."), status_code=303)


@router.post("/web/admin/exams/save")
def admin_save_exam(
    request: Request,
    course_id: int = Form(...),
    exam_date: str = Form(...),
    exam_shift: str = Form(...),
    exam_time: str = Form(...),
    exam_room: str = Form(...),
    exam_format: str = Form("Tự luận"),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_exams&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS exam_schedules ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER UNIQUE, "
        "exam_date TEXT NOT NULL, exam_time TEXT NOT NULL, "
        "exam_shift TEXT NOT NULL, exam_room TEXT NOT NULL, exam_format TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT OR REPLACE INTO exam_schedules "
        "(course_id, exam_date, exam_time, exam_shift, exam_room, exam_format) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (course_id, exam_date.strip(), exam_time.strip(), exam_shift.strip(), exam_room.strip(), exam_format.strip()),
    )
    conn.commit()
    return RedirectResponse(f"/?tab=admin_exams&course_id={course_id}&msg=" + quote_plus("Đã lưu lịch thi."), status_code=303)


@router.post("/web/admin/exams/assign-stt")
def admin_assign_exam_stt(
    request: Request,
    course_id: int = Form(...),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_exams&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    enr_cols = {r[1] for r in conn.execute("PRAGMA table_info(enrollments)")}
    if "exam_stt" not in enr_cols:
        conn.execute("ALTER TABLE enrollments ADD COLUMN exam_stt INTEGER")
    rows = conn.execute(
        "SELECT e.id FROM enrollments e "
        "JOIN class_sections cs ON e.section_id = cs.id "
        "JOIN students s ON e.student_id = s.id "
        "WHERE cs.course_id = ? AND e.status IN ('ENROLLED', 'REGISTERED') "
        "ORDER BY s.student_code ASC",
        (course_id,),
    ).fetchall()
    for idx, r in enumerate(rows, 1):
        conn.execute("UPDATE enrollments SET exam_stt = ? WHERE id = ?", (idx, r[0]))
    conn.commit()
    return RedirectResponse(
        f"/?tab=admin_exams&course_id={course_id}&msg=" + quote_plus(f"Đã phân chia STT cho {len(rows)} sinh viên."),
        status_code=303,
    )


@router.post("/web/admin/exams/delete")
def admin_delete_exam(
    request: Request,
    exam_id: int = Form(...),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_exams&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    conn.execute("DELETE FROM exam_schedules WHERE id = ?", (exam_id,))
    conn.commit()
    return RedirectResponse("/?tab=admin_exams&msg=" + quote_plus("Đã xóa lịch thi."), status_code=303)


def _build_tuition_workbook(conn: sqlite3.Connection) -> bytes:
    import io
    import math
    from openpyxl import Workbook

    conn.execute("""
        CREATE TABLE IF NOT EXISTS major_tuition (
            department TEXT PRIMARY KEY,
            base_fee_year1 INTEGER NOT NULL DEFAULT 450000,
            annual_increase_pct REAL NOT NULL DEFAULT 10.0,
            discount_pct INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.execute("CREATE TABLE IF NOT EXISTS system_config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    yr_row = conn.execute("SELECT value FROM system_config WHERE key = 'tuition_academic_year'").fetchone()
    tuition_year = yr_row[0] if yr_row else "2026-2027"

    mt_map = {}
    for r in conn.execute("SELECT department, base_fee_year1, annual_increase_pct, discount_pct FROM major_tuition").fetchall():
        mt_map[str(r[0]).strip().lower()] = (float(r[1]), float(r[2]), int(r[3]))

    st_rows = conn.execute(
        "SELECT id, student_code, full_name, class_group, major, academic_year FROM students ORDER BY student_code ASC"
    ).fetchall()

    wb = Workbook()
    ws = wb.active
    ws.title = "QuanLyHocPhi"
    ws.append([f"BẢNG QUẢN LÝ HỌC PHÍ SINH VIÊN - NIÊN KHÓA {tuition_year}"])
    ws.append([
        "STT", "Mã SV", "Họ và tên", "Lớp", "Ngành", "Năm học",
        "Số TC đã ĐK", "Đơn giá/TC (VNĐ)", "Tổng học phí (VNĐ)",
        "Miễn giảm (%)", "Tiền miễn giảm (VNĐ)", "Còn phải đóng (VNĐ)",
    ])

    for idx, st in enumerate(st_rows, 1):
        sid = st[0]
        code = str(st[1] or "")
        name = str(st[2] or "")
        cls = str(st[3] or "")
        maj = str(st[4] or "Sư phạm Tin học")
        yr = max(1, min(4, int(st[5] or 1)))

        cr_row = conn.execute(
            "SELECT COALESCE(SUM(c.credits), 0) "
            "FROM enrollments e "
            "JOIN class_sections cs ON e.section_id = cs.id "
            "JOIN courses c ON cs.course_id = c.id "
            "WHERE e.student_id = ? AND e.status IN ('ENROLLED', 'REGISTERED')",
            (sid,),
        ).fetchone()
        credits = int(cr_row[0] or 0)

        base, inc, disc_pct = mt_map.get(
            maj.strip().lower(),
            (450000.0, 10.0, 100 if "sư phạm" in maj.lower() else 0),
        )
        raw_unit = base * ((1.0 + inc / 100.0) ** (yr - 1))
        unit_fee = int(math.ceil(raw_unit / 50000.0) * 50000)
        total_fee = credits * unit_fee
        disc_fee = int(round(total_fee * disc_pct / 100.0))
        remain_fee = max(0, total_fee - disc_fee)

        ws.append([
            idx, code, name, cls, maj, f"Năm {yr}",
            credits, unit_fee, total_fee, disc_pct, disc_fee, remain_fee,
        ])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@router.get("/web/admin/tuition/export-excel")
def admin_export_tuition_excel(request: Request, conn: sqlite3.Connection = Depends(_get_db_from_app)):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?tab=admin_tuition&err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    data = _build_tuition_workbook(conn)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="quan_ly_hoc_phi.xlsx"'},
    )


@router.post("/web/admin/term/save")
def admin_save_term(
    request: Request,
    academic_year: str = Form(...),
    semester: str = Form("1"),
    conn: sqlite3.Connection = Depends(_get_db_from_app),
):
    if not _require_admin_cookie(request):
        return RedirectResponse("/?err=" + quote_plus("Không có quyền ADMIN."), status_code=303)
    nh = academic_year.strip() or "2026-2027"
    hk = semester.strip() if semester.strip() in ("1", "2", "3") else "1"
    conn.execute("CREATE TABLE IF NOT EXISTS system_config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('active_academic_year', ?)", (nh,))
    conn.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('active_semester', ?)", (hk,))
    conn.commit()
    referer = request.headers.get("referer", "/")
    back = referer.split("?")[0]
    sep = "&" if "?" in referer else "?"
    # Quay lại trang hiện tại trên cổng Admin
    return RedirectResponse("/?msg=" + quote_plus(f"Đã cập nhật Năm học {nh} - Học kỳ {hk}."), status_code=303)
