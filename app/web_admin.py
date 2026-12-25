"""Tab "Quản trị" (US7) cho giao diện web Python SSR.

Trang chỉ dựng khung HTML. ``web/js/admin.js`` gọi ``/api/admin/*`` bằng Bearer token ADMIN
(chính là token trong cookie đăng nhập của phiên hiện tại, chỉ được nhúng cho ADMIN).
Quyền thật vẫn được kiểm tra ở API: ACADEMIC_AFFAIR và STUDENT nhận 403.
"""

from __future__ import annotations

import html
from typing import Optional

ADMIN_ROLES = frozenset({"ADMIN"})
DAYS = [f"Thứ {n}" for n in range(2, 8)] + ["Chủ nhật"]


def _esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""))


def can_manage_sections(user: Optional[dict]) -> bool:
    return bool(user) and str(user.get("role", "")).upper() in ADMIN_ROLES


def denied_admin_panel() -> str:
    return (
        '<div class="portal-panel"><div class="portal-panel-header">Quản trị</div>'
        '<div class="portal-panel-body"><div class="toast error" style="position:static;">'
        "Bạn không có quyền quản trị lớp học phần (chỉ ADMIN).</div></div></div>"
    )


def render_admin_panel(token: str) -> str:
    days = "".join(f'<option value="{d}">{d}</option>' for d in DAYS)
    return f"""
<div class="portal-panel" id="admin-app" data-token="{_esc(token)}">
  <div class="portal-panel-header">Quản trị lớp học phần &amp; cổng đăng ký (ADMIN)</div>
  <div class="portal-panel-body">
    <div id="admin-notice" role="status" aria-live="polite"></div>

    <h3>Cổng đăng ký học phần</h3>
    <form id="window-form" class="admin-row">
      <label><input type="checkbox" id="admin-reg-open" /> Cho phép đăng ký và hủy</label>
      <label>Mở từ <input type="datetime-local" id="admin-reg-start" class="form-control" /></label>
      <label>Đến <input type="datetime-local" id="admin-reg-end" class="form-control" /></label>
      <button type="submit" class="btn btn-primary btn-sm" disabled>Lưu cổng đăng ký</button>
      <span id="reg-window-status" role="status" class="admin-status"></span>
    </form>

    <h3>Tạo lớp học phần</h3>
    <form id="create-form" class="admin-row">
      <select id="sec-course" class="form-control" aria-label="Môn học" required></select>
      <input id="sec-code" class="form-control" placeholder="Mã lớp (VD: TIN101.02)" required />
      <input id="sec-capacity" class="form-control" type="number" min="1" placeholder="Sĩ số tối đa" required />
      <select id="sec-day" class="form-control" aria-label="Thứ">{days}</select>
      <input id="sec-start" class="form-control" type="number" min="1" max="15" placeholder="Tiết đầu" required />
      <input id="sec-end" class="form-control" type="number" min="1" max="15" placeholder="Tiết cuối" required />
      <input id="sec-room" class="form-control" placeholder="Phòng" required />
      <input id="sec-lecturer" class="form-control" placeholder="Giảng viên" required />
      <button type="submit" class="btn btn-primary btn-sm" disabled>Tạo lớp</button>
      <button type="button" id="sec-cancel-edit" hidden>Hủy sửa</button>
    </form>

    <h3>Danh sách lớp học phần</h3>
    <div id="sections-status" role="status"></div>
    <div class="data-table-wrap">
      <table class="data-table" id="admin-sections">
        <thead><tr><th>ID</th><th>Mã lớp</th><th>Môn học</th><th>Giảng viên</th><th>Phòng</th>
        <th>Thứ / tiết đầu / tiết cuối</th><th>Sĩ số / tối đa</th><th>Thao tác</th></tr></thead>
        <tbody id="admin-sections-tbody"></tbody>
      </table>
    </div>
  </div>
</div>
<script src="/js/admin.js" defer></script>
"""
