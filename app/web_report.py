"""Tab "Báo cáo lớp học phần" (US8) cho giao diện web Python SSR.

- ``render_report_panel``: tỷ lệ lấp đầy + bảng sinh viên (AC8.1: STT, Mã SV, Họ tên,
  Lớp sinh hoạt, Email, Ngày giờ đăng ký).
- ``GET /web/report/export``: tải CSV/XLSX bằng cookie đăng nhập của giao diện web.
  Thiếu/sai phiên → 401, STUDENT → 403, và phản hồi bị từ chối không chứa dữ liệu sinh viên.

Danh sách, tổng số và sức chứa của mỗi lần xem/xuất lấy từ MỘT ảnh chụp nhất quán
(``build_report`` → ``SQLiteRepository.class_roster``).
"""

from __future__ import annotations

import html
import sqlite3
from typing import Literal, Optional

from fastapi import APIRouter, Cookie, Depends, Query
from fastapi.responses import JSONResponse, Response

from src.services.auth_service import InvalidTokenError, verify_token

from .reporting import build_report, export_csv, export_xlsx
from .repository import NotFoundError, SQLiteRepository

REPORT_ROLES = frozenset({"ADMIN", "ACADEMIC_AFFAIR"})
AUTH_COOKIE_NAME = "dkmh_token"
XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

router = APIRouter(tags=["Web UI report (Python SSR)"])


def _esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""))


def can_view_report(user: Optional[dict]) -> bool:
    return bool(user) and str(user.get("role", "")).upper() in REPORT_ROLES


def list_sections(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT cs.section_code, c.course_code, c.course_name, cs.enrolled_count, cs.max_capacity
        FROM class_sections cs JOIN courses c ON c.id = cs.course_id
        ORDER BY cs.section_code
        """
    ).fetchall()
    return [dict(r) for r in rows]


def denied_panel() -> str:
    return (
        '<div class="portal-panel"><div class="portal-panel-header">Báo cáo lớp học phần</div>'
        '<div class="portal-panel-body"><div class="toast error" style="position:static;">'
        "Bạn không có quyền xem báo cáo này (chỉ ADMIN / ACADEMIC_AFFAIR).</div></div></div>"
    )


def class_list_count(conn: sqlite3.Connection, class_id: str) -> Optional[int]:
    """Sĩ số hiển thị trên danh sách lớp (``class_sections.enrolled_count``)."""
    row = conn.execute(
        "SELECT enrolled_count FROM class_sections WHERE section_code = ?", (class_id,)
    ).fetchone()
    return None if row is None else int(row[0])


def reconcile_note(list_count: Optional[int], total: int) -> str:
    """Đối chiếu số sinh viên của báo cáo với sĩ số trên danh sách lớp (nghiệm thu US8)."""
    if list_count is None:
        return ""
    if list_count == total:
        return (
            '<div class="reconcile-ok" data-testid="reconcile">'
            f"&#10003; Khớp danh sách lớp (sĩ số {list_count}).</div>"
        )
    return (
        '<div class="reconcile-warn toast error" style="position:static;" data-testid="reconcile">'
        f"&#9888; Sĩ số trên danh sách lớp ({list_count}) khác báo cáo ({total}). "
        "Báo cáo tính từ các đăng ký còn hiệu lực; hãy báo quản trị viên đối soát dữ liệu lớp.</div>"
    )


def _fmt_time(value) -> str:
    return value.strftime("%d/%m/%Y %H:%M")


SEARCH_JS = r'''<div id="sec-result" style="margin-bottom:10px;color:#64748b;"></div>
<script>
(function () {
  var box = document.getElementById("sec-search"), sel = document.getElementById("class_id");
  var note = document.getElementById("sec-result"), all = Array.prototype.slice.call(sel.options);
  function plain(t) {
    return t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");
  }
  function find() {
    var key = plain(box.value.trim());
    var hit = all.filter(function (o) { return plain(o.text).indexOf(key) >= 0; });
    if (!hit.length) { note.textContent = "Không tìm thấy lớp phù hợp."; return; }
    sel.innerHTML = "";
    hit.forEach(function (o) { sel.appendChild(o); });
    sel.selectedIndex = 0;
    note.textContent = key ? "Tìm thấy " + hit.length + " lớp. Chọn lớp rồi bấm Xem báo cáo." : "";
    if (key && hit.length === 1) { sel.form.submit(); }
  }
  document.getElementById("sec-find").onclick = find;
  box.onkeydown = function (e) { if (e.key === "Enter") { e.preventDefault(); find(); } };
})();
</script>'''


def render_report_panel(conn: sqlite3.Connection, class_id: str, student_id: int = 0) -> str:
    sections = list_sections(conn)
    if not class_id and sections:
        class_id = next((s for s in sections if s["enrolled_count"]), sections[0])["section_code"]

    options = "".join(
        f'<option value="{_esc(s["section_code"])}"{" selected" if s["section_code"] == class_id else ""}>'
        f'{_esc(s["section_code"])} &ndash; {_esc(s["course_name"])} ({s["enrolled_count"]}/{s["max_capacity"]})</option>'
        for s in sections
    )

    report = None
    error = ""
    if class_id:
        try:
            report = build_report(SQLiteRepository(conn), class_id)
        except NotFoundError:
            error = "Không tìm thấy lớp học phần."

    toolbar = f"""
      <form method="get" action="/" class="report-toolbar" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px;">
        <input type="hidden" name="tab" value="report" />
        <input type="hidden" name="student_id" value="{int(student_id)}" />
        <input type="search" id="sec-search" class="form-control" placeholder="Tìm mã lớp, tên môn..." style="width:240px;" />
        <button type="button" id="sec-find" class="btn btn-sm btn-outline">Tìm</button>
        <label for="class_id"><strong>Lớp học phần:</strong></label>
        <select id="class_id" name="class_id" class="form-control" style="display:inline-block !important; width:auto; min-width:360px;">{options or '<option value="">Chưa có lớp học phần</option>'}</select>
        <button type="submit" class="btn btn-sm btn-outline">Xem báo cáo</button>"""
    if report:
        q = f"class_id={_esc(report.class_id)}"
        toolbar += (
            f'<a class="btn btn-sm btn-outline" style="text-decoration:none;" href="/web/report/export?{q}&amp;format=csv">Tải CSV</a>'
            f'<a class="btn btn-sm btn-outline" style="text-decoration:none;" href="/web/report/export?{q}&amp;format=xlsx">Tải XLSX</a>'
        )
    toolbar += "</form>" + SEARCH_JS

    if error:
        content = f'<div class="toast error" style="position:static;">{_esc(error)}</div>'
    elif report is None:
        content = '<div class="portal-panel-body">Chọn một lớp học phần để xem báo cáo.</div>'
    else:
        pct = round(report.fill_rate * 100, 1)
        summary = f"""
        <div class="report-summary" style="margin-bottom:12px;">
          <div><strong>{_esc(report.course_code)} &ndash; {_esc(report.course_name)}</strong>
               ({_esc(report.class_id)}) &bull; GV: {_esc(report.lecturer or '—')}
               {('&bull; ' + _esc(report.semester)) if report.semester else ''}</div>
          <div data-testid="fill-rate">Sĩ số: <strong>{report.total}/{report.capacity}</strong>
               &bull; Tỷ lệ lấp đầy: <strong>{pct}%</strong></div>
          {reconcile_note(class_list_count(conn, report.class_id), report.total)}
          <div class="fill-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{pct}"><span style="width:{min(100.0, pct)}%"></span></div>
        </div>"""
        if not report.rows:
            content = summary + '<div class="portal-panel-body">Lớp chưa có sinh viên đăng ký.</div>'
        else:
            body = "".join(
                "<tr>"
                f"<td>{r.index}</td><td>{_esc(r.student_id)}</td><td>{_esc(r.full_name)}</td>"
                f"<td>{_esc(r.class_group)}</td><td>{_esc(r.email)}</td><td>{_esc(_fmt_time(r.registered_at))}</td>"
                "</tr>"
                for r in report.rows
            )
            content = summary + (
                '<div style="overflow-x:auto;"><table class="info-kv-table report-table">'
                "<thead><tr><th>STT</th><th>Mã SV</th><th>Họ tên</th><th>Lớp sinh hoạt</th>"
                f"<th>Email</th><th>Ngày giờ đăng ký</th></tr></thead><tbody>{body}</tbody></table></div>"
            )

    return (
        '<div class="portal-panel"><div class="portal-panel-header">Báo cáo lớp học phần</div>'
        f'<div class="portal-panel-body">{toolbar}{content}</div></div>'
    )


def _get_db():
    from app.main import get_db

    yield from get_db()


@router.get("/web/report/export")
def web_report_export(
    class_id: str = Query(...),
    format: Literal["csv", "xlsx"] = Query("csv"),
    dkmh_token: Optional[str] = Cookie(default=None),
    conn: sqlite3.Connection = Depends(_get_db),
):
    headers = {"Cache-Control": "no-store"}
    if not dkmh_token:
        return JSONResponse({"detail": "Chưa đăng nhập"}, status_code=401, headers=headers)
    try:
        user = verify_token(dkmh_token)
    except InvalidTokenError:
        return JSONResponse({"detail": "Phiên đăng nhập không hợp lệ"}, status_code=401, headers=headers)
    if not can_view_report(user):
        return JSONResponse(
            {"detail": "Không có quyền xem hoặc xuất báo cáo"}, status_code=403, headers=headers
        )
    try:
        report = build_report(SQLiteRepository(conn), class_id)
    except NotFoundError:
        return JSONResponse({"detail": "Không tìm thấy lớp học phần"}, status_code=404, headers=headers)

    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in report.class_id)
    if format == "xlsx":
        data, media = export_xlsx(report), XLSX_MEDIA
    else:
        data, media = export_csv(report), "text/csv; charset=utf-8"
    headers["Content-Disposition"] = f'attachment; filename="lop_{safe}.{format}"'
    return Response(content=data, media_type=media, headers=headers)
