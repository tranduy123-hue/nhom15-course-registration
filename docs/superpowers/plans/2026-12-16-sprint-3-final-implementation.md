# Kế Hoạch Triển Khai Sprint 3 (Sprint Cuối) — Dọn Dẹp, Kết Nối Toàn Trình & Chuẩn Bị Nghiệm Thu

**Mục tiêu Sprint 3:** Hoàn thiện sản phẩm bàn giao cuối kỳ cho Giảng viên **Thầy Long Tran** — dọn dẹp các tệp rác/script bị commit nhầm sau Sprint 2, nối hoàn chỉnh `admin_router` (US7) và `reporting` (US8 + Email + RBAC) vào một cổng `app/main.py` duy nhất, hoàn thiện đăng nhập/phân quyền trên giao diện `web/`, cập nhật `README.md` và xác nhận toàn bộ 8 User Stories (`US1`–`US8`) chạy mượt từ Web UI đến SQLite.

**Thời gian dự kiến:** Sprint cuối (Tổng kết & Nghiệm thu đồ án)  
**Jira Project & Board:** [DKMH Board (ID: 4)](https://duygk45.atlassian.net/jira/software/c/projects/DKMH/boards/4)  
**GitHub Repository:** [tranduy123-hue/nhom15-course-registration](https://github.com/tranduy123-hue/nhom15-course-registration)

---

## 1. Hiện Trạng Sau Sprint 2 & Các Lỗi Tồn Đọng Cần Xử Lý Dứt Điểm

Qua rà soát code trực tiếp trên nhánh `main` (`9bca88b`, `136 passed`), hệ thống còn 4 vấn đề cần giải quyết ở Sprint cuối:

1. **Tồn tại 3 tệp rác / script bị commit nhầm ở thư mục gốc:**
   - `t -v` (6 dòng), tệp lỗi tên do copy nhầm lệnh terminal, và `main.py` (427 dòng — thực chất là script `apply_sprint2_backend.py` chưa được chạy vào `app/`).
   - Vì script đó chưa chạy nên trong `app/main.py`, API báo cáo **US8** vẫn chưa có cột `email` (`AC8.1`) và chưa gắn kiểm tra quyền `ADMIN`/`ACADEMIC_AFFAIR`.
2. **Router Admin US7 (`src/api/admin_routes.py`) chưa nối vào `app/main.py`:**
   - `/api/admin/*` hiện chỉ gắn trên `src/services/main.py` (app phụ). Khi chạy `uvicorn app.main:app`, các route Admin trả về `404`.
   - `src/api/dependencies.py` đang import `get_user_from_token` (chưa tồn tại trong `src/services/auth_service.py`) và đọc biến `DB_PATH` thay vì `CRMS_DB_PATH`.
3. **Giao diện `web/` còn lỗi HTML & thiếu luồng Auth / Báo cáo:**
   - `web/index.html` có thẻ `<button id="tab-btn-admin">` bị lồng bên trong `<button data-tab="timetable">`.
   - Chưa có màn hình đăng nhập thật (`POST /api/auth/login`) để lấy Bearer token phân biệt `STUDENT` vs `ADMIN`, và chưa có tab Báo cáo/Xuất CSV-XLSX (`US8`).
4. **Tài liệu & Kịch bản Demo cuối kỳ chưa cập nhật:**
   - `README.md` vẫn còn link board Jira cũ (`/projects/DKMH/boards`) và chưa cập nhật hướng dẫn chạy thống nhất 1 lệnh (`CRMS_AUTO_SEED=1 uvicorn app.main:app --reload`) cùng bộ tài khoản mẫu.

---

## 2. Phạm Vi & Bảng Phân Công Sprint 3 (4 Thành Viên — 12 SP)

| Thành viên | Jira Key | Điểm (SP) | Trọng tâm bàn giao | Nhánh Git đề xuất |
|:---|:---:|:---:|:---|:---|
| **Trần Duy** (`tranduy123-hue` - Lead) | `DKMH-21` | **3 SP** | Dọn rác root repo, nối `admin_router` + `get_user_from_token` vào `app/main.py`, chặn ĐK/Hủy khi đóng cổng ĐK | `feature/sprint3-cleanup-integration` |
| **Lê Quân Bảo** (`lequanbaodepzai`) | `DKMH-22` | **3 SP** | Áp dụng US8 (`email`, RBAC) vào `app/`, hoàn thiện tab Báo cáo/Xuất CSV-XLSX trên `web/` & `tests/test_report_rbac.py` | `feature/sprint3-us8-web-rbac` |
| **Phan Thanh Thịnh** (`phanthanhthinhptt27-cmd`) | `DKMH-23` | **3 SP** | Sửa HTML lồng `<button>`, làm form Đăng nhập/Xuất token thật trên `web/`, in TKB (`AC6.3`) & cập nhật E2E test | `feature/sprint3-web-auth-polish` |
| **Phan Văn Hào** (`phanvanhao1103-create`) | `DKMH-24` | **3 SP** | Nối tab Quản trị (Admin US7) trên `web/` gửi Bearer token, cập nhật `README.md` chuẩn bảo vệ & kiểm thử hồi quy | `feature/sprint3-admin-ui-docs` |

---

## 3. Kế Hoạch Chi Tiết Từng Nhiệm Vụ (Thứ Tự Thực Hiện)

### Giai đoạn 1 (Bước 1): Làm sạch nền & Nối toàn bộ Router (Trần Duy)
1. **Task của Trần Duy (`DKMH-21` — `feature/sprint3-cleanup-integration`):**
   - Xóa 3 tệp rác ở gốc repo (`t -v`, tệp tên chứa `uvicorn`, và script `main.py` sau khi Bảo lấy xong phần patch hoặc kiểm tra lại). *(Lưu ý: giữ nguyên phần patch logic bằng cách để Bảo áp dụng trực tiếp vào `app/` ở `DKMH-22`, không giữ file script ở root).*
   - Bổ sung `get_user_from_token(token, db_path=...)` vào `src/services/auth_service.py` (dùng `verify_token` + `AuthService.get_user_by_id`) và sửa `src/api/dependencies.py` dùng `CRMS_DB_PATH` thống nhất.
   - Include `admin_router` (`src/api/admin_routes.py`) vào `app/main.py`.
   - Tích hợp `assert_registration_open()` (`src/services/course_service.py`) vào `POST /api/registrations`, `POST /api/enrollments` và `DELETE /api/enrollments/{section_id}` khi cổng đăng ký đang đóng.
   - Viết `tests/test_final_integration.py` xác nhận `/api/admin/*` hoạt động trên `app.main:app` với Bearer token thật và chặn ĐK/Hủy khi cổng đóng.

### Giai đoạn 2 (Bước 2 — Song song 3 bạn sau khi Duy merge `DKMH-21`)
2. **Task của Lê Quân Bảo (`DKMH-22` — `feature/sprint3-us8-web-rbac`):**
   - Cập nhật `app/models.py` (`Student.email`), `app/repository.py`, `app/reporting.py` (`ReportRow.email`, cột `Email` trong JSON/CSV/XLSX theo `AC8.1`).
   - Gắn phân quyền `ADMIN` / `ACADEMIC_AFFAIR` cho `GET /api/classes/{class_id}/enrollments/report` & `/export`, cập nhật `tests/test_api.py`, `tests/test_reporting.py` và thêm `tests/test_report_rbac.py`.
   - Thêm tab **Báo cáo lớp (Admin/GV)** trên `web/` gọi `/report` & tải `.csv`/`.xlsx` có kèm Bearer token.

3. **Task của Phan Thanh Thịnh (`DKMH-23` — `feature/sprint3-web-auth-polish`):**
   - Sửa lỗi cấu trúc HTML trong `web/index.html` (tách nút `#tab-btn-admin` ra khỏi nút `Thời khóa biểu`, sửa tiêu đề trang `CRMS - Nhóm 15 | Cổng Đăng ký học phần`).
   - Thêm modal/form **Đăng nhập** (`POST /api/auth/login`) và nút **Đăng xuất** trong `web/`, lưu token + role vào `sessionStorage`/`localStorage`, gửi header `Authorization: Bearer ...` khi gọi API; tự động ẩn/hiện tab Quản trị & Báo cáo theo role `ADMIN`.
   - Hoàn thiện nút **In Thời khóa biểu** (`window.print()` + `@media print` cho `AC6.3`) và mở rộng `tests/test_e2e_dkmh18.py` kiểm tra luồng có đăng nhập.

4. **Task của Phan Văn Hào (`DKMH-24` — `feature/sprint3-admin-ui-docs`):**
   - Hoàn thiện JS cho tab **Quản trị (Admin)** trong `web/` (`saveRegistrationWindow`, `handleCreateSection`, chỉnh sửa sĩ số tối đa) gửi Bearer token `ADMIN` tới `/api/admin/*` và load danh sách lớp trực tiếp từ API.
   - Cập nhật [README.md](file:///d:/Projects/DUY/nhom15-course-registration/README.md):
     - Sửa link Jira Board thành `https://duygk45.atlassian.net/jira/software/c/projects/DKMH/boards/4`.
     - Chuẩn hóa hướng dẫn chạy 1 lệnh (`CRMS_AUTO_SEED=1`, `uvicorn app.main:app --reload`), tài khoản demo (`admin`/`admin123`, `25s1020032`/`student123`), bảng API endpoints US1–US8 và kịch bản demo bảo vệ.
   - Chạy `pytest -v` toàn bộ lần cuối bảo đảm không lỗi, không warning bất thường.

---

## 4. Checklist Nghiệm Thu Cuối Kỳ (Definition of Done - Release)

- [ ] Root repo sạch sẽ, không còn file tạm/file lỗi tên/script patch dư thừa.
- [ ] Chạy duy nhất `uvicorn app.main:app --reload` (kèm `CRMS_AUTO_SEED=1`) mở `http://127.0.0.1:8000/` thao tác trọn vẹn cả 8 User Stories (`US1`–`US8`) theo đúng vai trò `STUDENT` và `ADMIN`.
- [ ] Toàn bộ test suite `pytest -v` pass 100%, GitHub Actions CI xanh trên `main`.
- [ ] Tất cả task Sprint 0 → Sprint 3 (`DKMH-1`..`DKMH-24`) đều chuyển `Done` và đóng `Sprint 3` trên Jira `DKMH Board`.
