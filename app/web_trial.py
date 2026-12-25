from __future__ import annotations

import html
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.seed_data import seed_database
from src.services.connection import DatabaseManager
from src.services.course_service import get_open_sections, search_courses

_TMP_DIR = tempfile.TemporaryDirectory(prefix="dkmh16_trial_")
_DB_PATH = Path(_TMP_DIR.name) / "trial_dkmh.db"
_DB = DatabaseManager(_DB_PATH)
seed_database(_DB)


def _render_page(
    keyword: str,
    semester: str,
    department: str,
    course_code: str,
    courses: list[dict[str, Any]],
    sections: list[dict[str, Any]],
    message: str = "",
) -> str:
    course_rows = "".join(
        f"<tr>"
        f"<td>{html.escape(str(c.get('course_code', '')))}</td>"
        f"<td>{html.escape(str(c.get('course_name', '')))}</td>"
        f"<td>{html.escape(str(c.get('credits', '')))}</td>"
        f"<td>{html.escape(str(c.get('department', '')))}</td>"
        f"</tr>"
        for c in courses
    ) or "<tr><td colspan='4'>Không có môn học phù hợp.</td></tr>"

    section_rows = "".join(
        f"<tr>"
        f"<td>{html.escape(str(s.get('section_code', '')))}</td>"
        f"<td>{html.escape(str(s.get('course_code', '')))} - {html.escape(str(s.get('course_name', '')))}</td>"
        f"<td>{html.escape(str(s.get('lecturer', '')))}</td>"
        f"<td>{html.escape(str(s.get('schedule', '')))}</td>"
        f"<td>{html.escape(str(s.get('room', '')))}</td>"
        f"<td>{s.get('enrolled_count', 0)}/{s.get('max_capacity', 0)} (còn {s.get('remaining_slots', 0)})</td>"
        f"<td><strong>{html.escape(str(s.get('status', '')))}</strong></td>"
        f"</tr>"
        for s in sections
    ) or "<tr><td colspan='7'>Không có lớp học phần nào khớp bộ lọc.</td></tr>"

    notice = f"<p style='padding:8px 12px;background:#eef6ff;border:1px solid #9ec5fe;'>{html.escape(message)}</p>" if message else ""

    return f"""<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <title>Hệ thống quản lý vả đăng ký học phần</title>
  <style>
    body {{ font-family: system-ui, sans-serif; max-width: 1080px; margin: 24px auto; padding: 0 16px; color: #1f2937; }}
    form {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 18px; align-items: end; }}
    label {{ display: flex; flex-direction: column; font-size: 13px; gap: 4px; }}
    input, button {{ padding: 6px 10px; font-size: 14px; }}
    table {{ width: 100%; border-collapse: collapse; margin-bottom: 24px; font-size: 14px; }}
    th, td {{ border: 1px solid #d1d5db; padding: 8px; text-align: left; }}
    th {{ background: #f3f4f6; }}
    .badge {{ display: inline-block; padding: 2px 8px; background: #fef3c7; border: 1px solid #f59e0b; font-size: 12px; }}
  </style>
</head>
<body>
  <span class="badge">TRIAL ISOLATED MODE — spike/DKMH-16-web-ui-trial</span>
  <h1>Đăng ký học phần — Bản thử nghiệm tối giản</h1>
  {notice}
  <form method="get" action="/">
    <label>Từ khóa môn
      <input type="text" name="keyword" value="{html.escape(keyword)}" placeholder="VD: TIN101 hoặc Python" />
    </label>
    <label>Học kỳ
      <input type="text" name="semester" value="{html.escape(semester)}" />
    </label>
    <label>Khoa
      <input type="text" name="department" value="{html.escape(department)}" placeholder="VD: CNTT" />
    </label>
    <label>Mã học phần
      <input type="text" name="course_code" value="{html.escape(course_code)}" placeholder="VD: TIN101" />
    </label>
    <button type="submit">Lọc dữ liệu</button>
    <a href="/">Đặt lại</a>
  </form>

  <h2>Danh mục môn học ({len(courses)})</h2>
  <table>
    <thead>
      <tr><th>Mã môn</th><th>Tên môn</th><th>Tín chỉ</th><th>Khoa</th></tr>
    </thead>
    <tbody>{course_rows}</tbody>
  </table>

  <h2>Lớp học phần đang mở ({len(sections)})</h2>
  <table>
    <thead>
      <tr><th>Mã lớp</th><th>Học phần</th><th>Giảng viên</th><th>Lịch học</th><th>Phòng</th><th>Sĩ số</th><th>Trạng thái</th></tr>
    </thead>
    <tbody>{section_rows}</tbody>
  </table>
</body>
</html>"""


class TrialHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        keyword = params.get("keyword", [""])[0]
        semester = params.get("semester", ["2026-1"])[0]
        department = params.get("department", [""])[0]
        course_code = params.get("course_code", [""])[0]

        courses = search_courses(_DB, keyword=keyword)
        sections = get_open_sections(
            _DB,
            semester=semester,
            department=department or None,
            course_code=course_code or None,
        )

        body = _render_page(
            keyword=keyword,
            semester=semester,
            department=department,
            course_code=course_code,
            courses=courses,
            sections=sections,
            message=f"Đang đọc dữ liệu mẫu độc lập từ DB tạm: {_DB_PATH.name}",
        ).encode("utf-8")

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        return


def main(host: str = "127.0.0.1", port: int = 8088) -> None:
    server = ThreadingHTTPServer((host, port), TrialHandler)
    print(f"Trial Minimal Web UI chạy tại http://{host}:{port} (Ctrl+C để dừng)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        _TMP_DIR.cleanup()


if __name__ == "__main__":
    main()
