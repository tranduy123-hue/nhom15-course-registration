# Kế Hoạch Triển Khai Sprint 2 — Tích Hợp Toàn Trình & Hoàn Thiện US5–US8 (CRMS)

**Mục tiêu Sprint 2:** Hợp nhất toàn bộ hệ thống về **một ứng dụng FastAPI + SQLite duy nhất** tại `app/main.py` (gắn router US2 từ `src/services/courses.py`, mount giao diện `web/` từ `DKMH-16`, chạy seed data thống nhất), đồng thời hoàn thiện end-to-end **4 User Story còn lại (US5–US8, 16 SP)** cả ở Backend API lẫn Web UI và kiểm thử E2E.

**Thời gian dự kiến:** Tuần 2–3 (sau khi hoàn tất Sprint 1: `DKMH-13`, `DKMH-14`, `DKMH-15`, `DKMH-16` đều `Done`)  
**Jira Project & Board:** [DKMH Board (ID: 4)](https://duygk45.atlassian.net/jira/software/c/projects/DKMH/boards/4)  
**GitHub Repository:** [tranduy123-hue/nhom15-course-registration](https://github.com/tranduy123-hue/nhom15-course-registration)

---

## 1. Hiện Trạng Sau Sprint 1 & Khoảng Trống Cần Khép Lại Trong Sprint 2

Sau Sprint 1, bộ test đạt **`125 passed`** và các thành phần lõi đều đã có mặt, nhưng còn **3 điểm tách rời** cần nối liền trong Sprint 2:

1. **Hai ứng dụng FastAPI chạy riêng & lệch bảng `users`:**
   - `app/main.py` có Auth (`US1`), Atomic Registration (`US3`), Validation (`US4`), Report/Export (`US8`), dùng `CRMS_DB_PATH` (`course_registration.db`) và bảng `users` của `src/services/auth_service.py` (`full_name`, `student_code`, `failed_attempts`, `locked_until`, PBKDF2 `salt$hash`).
   - `src/services/main.py` chạy FastAPI app thứ hai chỉ chứa `courses_router` (`US2` ở `src/services/courses.py`), đọc `src/services/dependencies.py` (`data/course_registration.db`).
   - `src/services/connection.py` định nghĩa `users` khác (`student_id`, `is_active`) và `_hash_password` dùng SHA-256 trần; nếu `SCHEMA_DDL` chạy trước `AuthService`, bảng `users` bị thiếu cột.
2. **Giao diện `web/` chưa gọi API thật:**
   - `web/index.html`, `web/js/store.js`, `web/js/ui.js` hiện chạy tĩnh qua `python -m http.server 8080 --directory web` và lưu dữ liệu giả lập trong `localStorage` (`web/js/data.js`), chưa đăng nhập/đọc/ghi qua FastAPI & SQLite.
3. **Thiếu HTTP API + Web UI cho US5 (Hủy môn), US6 (TKB & Học phí), US7 (Admin CRUD & Cổng đăng ký) và màn hình US8 (Xuất danh sách):**
   - Tầng service đã có `EnrollmentCancellationService` (`src/services/enrollment_service.py`), `PersonalScheduleTuitionService` (`src/services/schedule_tuition_service.py`), `create_section`/`update_section_capacity` (`src/services/course_service.py`), nhưng chưa expose lên `app/main.py` và chưa gắn vào `web/`.

---

## 2. Phạm Vi & Bảng Phân Công Sprint 2 (4 Thành Viên)

| Thành viên | US / Backlog liên quan | Task Sprint 2 (Jira) | Mục tiêu bàn giao chính | Nhánh Git đề xuất |
|:---|:---|:---|:---|:---|
| **Trần Duy** (`tranduy123-hue` - Lead) | Hợp nhất kiến trúc US1–US4 | Hợp nhất 1 cổng FastAPI + SQLite + Mount `web/` + Seed Auth chuẩn | Gắn `courses_router` vào `app/main.py`, thống nhất schema `users` & đường dẫn DB, tích hợp validation US4 vào `/api/registrations`, mount `web/` tại `/` & nạp seed từ `app/seed_data.py` | `feature/sprint2-unified-runtime` |
| **Phan Thanh Thịnh** (`phanthanhthinhptt27-cmd`) | `DKMH-9` (US5 - 3 SP), `DKMH-10` (US6 - 3 SP) | API Sinh viên (Hủy môn US5, TKB/Học phí US6) & Nối `web/` gọi API thật + E2E | Thêm `DELETE /api/enrollments/{section_id}` (hoặc `/cancel`) & `GET /api/students/{student_id}/schedule`, nối `web/js/store.js` + `ui.js` gọi API thật kèm Bearer token, viết `tests/test_e2e_flow.py` | `feature/sprint2-student-api-web` |
| **Phan Văn Hào** (`phanvanhao1103-create`) | `DKMH-11` (US7 - 5 SP) | Admin CRUD Lớp học phần, Mở/Đóng cổng ĐK (US7) & Tab Admin trên `web/` | Thêm API `/api/admin/sections` (CRUD + chỉnh sĩ số tối đa bảo vệ bằng role `ADMIN`) & cấu hình thời gian mở/đóng cổng đăng ký, nối tab Admin trên `web/` + `tests/test_admin_api.py` | `feature/sprint2-admin-us7` |
| **Lê Quân Bảo** (`lequanbaodepzai`) | `DKMH-12` (US8 - 5 SP) | Hoàn thiện Báo cáo/Xuất CSV-XLSX (US8) trên `web/` & Kiểm thử hồi quy toàn trình | Bổ sung trường `email` vào report (đúng `AC8.1`), thêm giao diện xem báo cáo tỷ lệ lấp đầy & tải CSV/XLSX trên `web/`, test RBAC Admin/Lecturer cho US8 & bổ sung regression tests | `feature/sprint2-reporting-qa` |

---

## 3. Kế Hoạch Chi Tiết Từng Nhiệm Vụ (Thứ Tự Phụ Thuộc)

### Giai đoạn 1 (Ngày 1–2): Hợp Nhất Runtime & Database (Trần Duy)
1. **Task của Trần Duy (`feature/sprint2-unified-runtime` — Làm trước để 3 bạn kéo `main` mới về làm tiếp):**
   - **Thống nhất bảng `users` & seed:** Đồng bộ định nghĩa bảng `users` trong `src/services/connection.py` khớp `src/services/auth_service.py` (dùng PBKDF2 `hash_password`, đủ cột `full_name`, `student_code`, `failed_attempts`, `locked_until`).
   - **Hợp nhất DB dependency & app entry tại `app/main.py`:**
     - Cho `src/services/dependencies.py` dùng chung đường dẫn `CRMS_DB_PATH` với `app/main.py`.
     - Include `courses_router` (`src/services/courses.py`) vào `app/main.py` để `/api/courses`, `/api/sections`, `/api/sections/{section_id}` chạy cùng cổng `8000` với Auth/Enrollment/Reporting.
     - Thêm hook startup/helper nạp `app/seed_data.py` + tài khoản mẫu (`sv01..sv03`, `admin`) an toàn, idempotent khi chạy local.
     - Mount static files `web/` vào `app/main.py` (phục vụ tại `/`) để chỉ cần chạy `uvicorn app.main:app --reload` là dùng được cả Web UI lẫn Swagger `/docs`.
   - **Khép lỗ hổng US3+US4 ở `/api/registrations`:** Bảo đảm `/api/registrations` gọi luôn `validate_enrollment` (hoặc truyền `prerequisite_validator` + `conflict_detector` vào `RegistrationService`) để không có cửa sau bỏ qua kiểm tra tiên quyết/trùng lịch/24 tín chỉ.
   - Viết test kiểm tra `/`, `/api/courses`, `/api/sections` và validation trên `/api/registrations` trong `tests/test_unified_app.py`.

### Giai đoạn 2 (Ngày 2–5): Triển Khai API + Web UI Theo Tính Năng (Thịnh, Hào, Bảo song song)
2. **Task của Phan Thanh Thịnh (`feature/sprint2-student-api-web`):**
   - **Backend (`app/main.py` hoặc `app/routers/student.py`):**
     - `POST /api/enrollments/cancel` (hoặc `DELETE /api/enrollments/{section_id}`): xác thực Bearer token + kiểm tra quyền sở hữu sinh viên, gọi `EnrollmentCancellationService`, kiểm tra trạng thái cổng đăng ký (`AC5.4`), trả chỗ ngay lập tức.
     - `GET /api/students/{student_id}/schedule?semester=...`: gọi `ScheduleTuitionService`, trả ma trận thời khóa biểu theo tuần (`day_of_week`, `start_period`, `end_period`) và bảng kê học phí tạm tính (`AC6.1`, `AC6.2`).
   - **Frontend (`web/`):**
     - Thêm form đăng nhập (nhập username/password gọi `POST /api/auth/login`, lưu Bearer token) thay cho dropdown giả lập chỉ đổi SV local (hoặc giữ chế độ demo switch khi cần).
     - Nối tab **Đăng ký học phần** với `GET /api/sections`, `POST /api/enrollments/validate`, `POST /api/enrollments`, `POST /api/enrollments/cancel`; tab **Thời khóa biểu** với `GET /api/students/{student_id}/schedule` và nút in TKB (`window.print()` / CSS `@media print` cho `AC6.3`).
   - **Test:** Viết `tests/test_e2e_flow.py` kiểm thử trọn luồng HTTP: Login → Search → Validate Fail → Enroll → View Schedule/Tuition → Cancel → Verify Slot Freed.

3. **Task của Phan Văn Hào (`feature/sprint2-admin-us7`):**
   - **Backend (bảo vệ bằng role `ADMIN` qua `get_current_user`):**
     - `POST /api/admin/sections`: mở lớp học phần mới (`create_section` trong `src/services/course_service.py`).
     - `PATCH /api/admin/sections/{section_id}`: cập nhật phòng, giảng viên, lịch, sĩ số tối đa (`update_section_capacity`, chặn giảm xuống thấp hơn `enrolled_count` theo `AC7.2`).
     - Bảng/cấu hình `registration_settings` (`is_open`, `open_at`, `close_at`, `semester`) cùng `GET/PUT /api/admin/registration-window` (`AC7.3`), kết nối kiểm tra đóng/mở cổng với US3 (đăng ký) và US5 (hủy môn).
   - **Frontend (`web/`):** Thêm tab **Quản trị (Admin)** (chỉ hiện khi user có role `ADMIN`) để mở lớp, sửa sĩ số tối đa và bật/tắt cổng đăng ký.
   - **Test:** Viết `tests/test_admin_api.py` (chặn `STUDENT` với `403`, test nâng/hạ sĩ số và đóng/mở cổng đăng ký).

4. **Task của Lê Quân Bảo (`feature/sprint2-reporting-qa`):**
   - **Backend (`app/reporting.py`, `app/repository.py`, `app/main.py`):**
     - Bổ sung `email` sinh viên vào `ReportRow`, JSON report và CSV/XLSX export để đáp ứng đủ `AC8.1` (`STT, Mã SV, Họ tên, Email, Ngày giờ đăng ký`).
     - Bảo vệ `GET /api/classes/{class_id}/enrollments/report` và `/export` theo phân quyền `ADMIN` / `ACADEMIC_AFFAIR` (hoặc giữ tương thích test cũ bằng dependency rõ ràng).
   - **Frontend (`web/`):** Bổ sung panel/tab **Báo cáo lớp học phần** (chọn lớp → xem tỷ lệ lấp đầy `fill_rate`, bảng sinh viên, bấm tải trực tiếp file `.csv` / `.xlsx`).
   - **QA & Regression:** Kiểm tra toàn bộ 8 User Stories (`US1`–`US8`) theo `docs/superpowers/specs/2026-11-24-course-registration-design.md`, cập nhật test ở `tests/test_reporting.py` và bổ sung test kiểm tra luồng đóng cổng đăng ký + export.

---

## 4. Quy Trình Pull Request & Definition of Done (DoD) Sprint 2

1. **Thứ tự làm việc:** Trần Duy hoàn thành & merge nhánh `feature/sprint2-unified-runtime` vào `main` trước; sau đó Thịnh, Hào, Bảo `git pull origin main` tạo nhánh riêng và mở PR về `main`.
2. **Tiêu chuẩn Commit & PR:**
   - Commit format: `[DKMH-X] feat|fix|test: mô tả rõ ràng`.
   - Không merge nhánh tạo từ lịch sử cũ trước ngày 25/11; GitHub Actions CI (`pytest -v`) phải **xanh 100%** trước khi merge.
3. **Definition of Done Sprint 2:**
   - Chỉ cần chạy **một lệnh duy nhất** `uvicorn app.main:app --reload` tại `http://127.0.0.1:8000` để vận hành toàn bộ Web UI + API + SQLite.
   - Đáp ứng đủ Acceptance Criteria của cả **US1–US8** (`DKMH-5`..`DKMH-12`) và pass toàn bộ bộ test `pytest` không lỗi, không skip.
   - Toàn bộ task Sprint 2 (`DKMH-17`..`DKMH-20`) chuyển sang `Done` trên Jira trước hạn nộp Sprint 2.
