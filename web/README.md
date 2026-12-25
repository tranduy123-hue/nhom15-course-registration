# Thư mục `web/`

Giao diện chính được dựng từ server (`app/web_ui.py`). Thư mục này chỉ chứa tài nguyên tĩnh:

- `css/styles.css`: giao diện cho mọi tab.
- `js/admin.js`: tab **Quản trị (US7)**, chỉ ADMIN thấy. Tải danh sách lớp và cổng đăng ký từ `/api/admin/sections` và `/api/admin/registration-window` bằng Bearer token ADMIN; tạo, sửa, xóa lớp (có xác nhận) và đóng/mở cổng.

Tài nguyên được phục vụ với `Cache-Control: no-cache` để trình duyệt luôn lấy bản mới.
Cách cài đặt, chạy, tài khoản demo và bảng API: xem [README.md](../README.md).
