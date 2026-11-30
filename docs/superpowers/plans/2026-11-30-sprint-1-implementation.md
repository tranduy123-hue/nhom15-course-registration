# Kế Hoạch Triển Khai Sprint 1 — Hệ Thống Quản Lý Và Đăng Ký Môn Học (CRMS)

**Mục tiêu Sprint 1:** Hợp nhất hai nhánh kiến trúc hiện tại (`src/services/` SQLite và `app/` FastAPI `InMemoryRepository`), xử lý triệt để lệch schema CSDL, hoàn thiện luồng API + giao diện Web MVP end-to-end cho **4 User Story *Must have* (US1–US4, 21 SP)** và chuẩn bị điểm nối sẵn sàng cho Sprint 2 (US5–US8).

**Thời gian dự kiến:** Tuần 1–2 (sau Sprint 0, nộp theo lịch Sprint 1 của Thầy Long Tran)  
**Jira Project & Board:** [DKMH Board (ID: 4)](https://duygk45.atlassian.net/jira/software/c/projects/DKMH/boards/4)  
**GitHub Repository:** [tranduy123-hue/nhom15-course-registration](https://github.com/tranduy123-hue/nhom15-course-registration)

---

## 1. Hiện Trạng Code Sau Sprint 0 & Vấn Đề Cần Giải Quyết Ngay Trong Sprint 1

1. **Tách đôi kiến trúc dữ liệu:**
   - `src/services/` (Duy, Hào, Thịnh) dùng SQLite qua `DatabaseManager` (`src/services/connection.py`).
   - `app/` (Bảo) dùng FastAPI (`app/main.py`) với `InMemoryRepository` (`app/repository.py`).
   - Hai bên chưa nối với nhau thành một ứng dụng chạy thống nhất trên cùng một database.
2. **Lệch Schema SQLite & vị trí file test:**
   - `SCHEMA_DDL` trong `src/services/connection.py` định nghĩa `class_sections` với `day_of_week, start_period, end_period`, chưa có cột `schedule`, `status` và chưa có bảng `users` cho `auth_service.py`.
   - `src/services/course_service.py` đang truy vấn `cs.schedule` và `cs.status`.
   - 3 file test (`src/services/test_database.py`, `src/services/test_courses.py`, `src/services/test_admin_courses.py`) đang nằm ngoài `tests/` nên `pytest.ini` (`testpaths = tests`) không chạy chúng trong CI.
3. **Thiếu API Auth/Courses/Registration đầy đủ & Giao diện Web Demo:**
   - `app/main.py` mới có route US4 (`validate`, `enroll`) và US8 (`report`, `export`), chưa có API cho US1 (`auth`), US2 (`courses`, `sections`), US3 (đăng ký atomic trên SQLite) và chưa có Web UI cho người dùng thao tác trực tiếp.

---

## 2. Phạm Vi & Bảng Phân Công Sprint 1 (4 Thành Viên)

| Thành viên | US / Backlog liên quan | Task Sprint 1 (Jira) | Mục tiêu bàn giao chính | Nhánh Git đề xuất |
|:---|:---|:---|:---|:---|
| **Phan Văn Hào** (`phanvanhao1103-create`) | `DKMH-6` (US2 - 5 SP) | Chuẩn hóa SQLite Schema, gom Tests & API Tra cứu | Hợp nhất `SCHEMA_DDL` (bảng `users`, `class_sections.status/schedule`), seed data chuẩn, chuyển `test_*.py` vào `tests/`, viết `GET /api/courses` & `GET /api/sections` | `feature/sprint1-db-us2-api` |
| **Trần Duy** (`tranduy123-hue` - Lead) | `DKMH-5` (US1 - 3 SP), `DKMH-7` (US3 - 8 SP) | Tích hợp SQLite vào FastAPI, Auth API (US1) & Atomic Registration API (US3) | Thay `InMemoryRepository` bằng SQLite `DatabaseManager`, hoàn thiện lockout 5 lần + token phiên (`POST /api/auth/login`, `/register`, `/me`) & `POST /api/registrations` + test concurrency | `feature/sprint1-core-auth-reg` |
| **Lê Quân Bảo** (`lequanbaodepzai`) | `DKMH-8` (US4 - 5 SP) | Chuyển Rule Validation & Reporting đọc từ SQLite | Nối `app/validation.py` và `app/reporting.py` sang đọc SQLite (tiên quyết, trùng tiết `day_of_week/start_period/end_period`, giới hạn 24 tín chỉ), thống nhất với `RegistrationService` + integration tests | `feature/sprint1-sqlite-validation` |
| **Phan Thanh Thịnh** (`phanthanhthinhptt27-cmd`) | Hỗ trợ `DKMH-9` (US5), `DKMH-10` (US6) & Demo MVP | Xây dựng Web UI tối giản & Test E2E luồng sinh viên | Dựng trang Web HTML/CSS/JS phục vụ từ FastAPI (`/`) cho luồng *Đăng nhập → Tra cứu lớp → Validate & Đăng ký*, nối trước endpoint xem TKB/hủy môn & viết test E2E | `feature/sprint1-web-ui-e2e` |

---

## 3. Kế Hoạch Chi Tiết Từng Nhiệm Vụ (Thứ Tự Phụ Thuộc)

### Giai đoạn 1 (Ngày 1–2): Chuẩn hóa nền DB & Hợp nhất FastAPI Dependency
1. **Task của Phan Văn Hào (`feature/sprint1-db-us2-api`) — Làm trước để mở đường cho cả nhóm:**
   - Cập nhật `src/services/connection.py` (`SCHEMA_DDL`):
     - Bổ sung bảng `users (id, username, password_hash, role, student_id, failed_attempts, locked_until)` khớp `auth_service.py`.
     - Đồng bộ `class_sections`: giữ `day_of_week, start_period, end_period` và bổ sung cột `status TEXT NOT NULL DEFAULT 'OPEN'` (+ helper/computed schedule text nếu `course_service.py` cần).
   - Cập nhật `src/services/course_service.py` để khớp 100% `SCHEMA_DDL` (hết lỗi thiếu cột).
   - Tạo script/hàm `seed_sample_data(db: DatabaseManager)` nạp sẵn dữ liệu mẫu (tài khoản SV/Admin, 4+ môn học có tiên quyết, 4+ lớp học phần).
   - Di chuyển `src/services/test_database.py`, `test_courses.py`, `test_admin_courses.py` vào `tests/` (chỉ giữ test chuẩn trong `tests/`), xác nhận `pytest` xanh 100%.
   - Thêm router `app/routers/courses.py` (hoặc vào `app/main.py`): `GET /api/courses?keyword=...` và `GET /api/sections?semester=...&department=...`.

### Giai đoạn 2 (Ngày 2–4): Auth/Registration API + SQLite Validation (Song song Duy & Bảo)
2. **Task của Trần Duy (`feature/sprint1-core-auth-reg`):**
   - Bổ sung `get_db()` dependency vào `app/main.py` dùng `DatabaseManager` (hỗ trợ override trong test `TestClient`).
   - Hoàn thiện `src/services/auth_service.py`: thêm khóa tạm thời khi nhập sai mật khẩu quá 5 lần (`AC1.3`), phát hành & verify token phiên (HMAC-SHA256 / signed token) kèm phân quyền `STUDENT` / `ADMIN`.
   - Thêm endpoints: `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`.
   - Nối `RegistrationService` (`src/services/registration_service.py`) lên HTTP (`POST /api/registrations` hoặc hợp nhất với `/api/enrollments`) với kiểm tra đồng thời `BEGIN IMMEDIATE`.
   - Viết tests `tests/test_auth_api.py` & `tests/test_registration_api.py`.

3. **Task của Lê Quân Bảo (`feature/sprint1-sqlite-validation`):**
   - Tạo adapter `SQLiteRepository` trong `app/repository.py` (hoặc cập nhật `app/validation.py` + `app/reporting.py`) đọc trực tiếp từ `DatabaseManager` SQLite (`students`, `courses`, `prerequisites`, `academic_records`, `class_sections`, `enrollments`).
   - Đảm bảo kiểm tra đủ 3 điều kiện US4 trên dữ liệu SQLite:
     - Môn tiên quyết (`academic_records.is_passed = 1`, điểm >= 5.0).
     - Trùng lịch theo `(day_of_week, start_period, end_period)` cùng học kỳ.
     - Giới hạn tổng tín chỉ tối đa (24 tín chỉ/học kỳ).
   - Giữ `POST /api/enrollments/validate`, `GET /api/classes/{class_id}/enrollments/report`, `GET /api/classes/{class_id}/enrollments/export` chạy mượt trên dữ liệu SQLite thật.
   - Viết test tích hợp `tests/test_validation_sqlite.py` và cập nhật `tests/test_api.py`, `tests/test_reporting.py`.

### Giai đoạn 3 (Ngày 4–6): Web UI Demo & Test Tích Hợp End-to-End
4. **Task của Phan Thanh Thịnh (`feature/sprint1-web-ui-e2e`):**
   - Tạo thư mục `app/static/` (`index.html`, `app.js`, `styles.css`) và mount static files / route `GET /` trong `app/main.py`.
   - Giao diện Web tối giản nhưng sạch sẽ, đủ thao tác demo cho Thầy xem:
     - Form đăng nhập SV/Admin (hiển thị role & token).
     - Bảng tra cứu môn học & lớp học phần mở (tìm theo từ khóa, lọc học kỳ/khoa, hiện sĩ số còn trống).
     - Nút **Kiểm tra hợp lệ** & **Đăng ký học phần** (hiển thị rõ thông báo lỗi nếu thiếu tiên quyết hoặc trùng lịch).
     - Tab **Lớp đã đăng ký / Thời khóa biểu & Học phí tạm tính** (gọi trước `ScheduleTuitionService` & `EnrollmentCancellationService` qua `GET /api/students/{student_id}/schedule` và `DELETE /api/enrollments/{enrollment_id}`).
   - Viết bộ kiểm thử end-to-end `tests/test_e2e_flow.py` đi từ Login → Search → Validate Fail → Register Success → View Timetable → Cancel.

---

## 4. Quy Trình Merge & Definition of Done (DoD) Cho Sprint 1

1. **Luồng Git:** Mỗi thành viên tạo nhánh mới từ `main`, commit theo chuẩn `[DKMH-X] type: message`, mở Pull Request về `main`.
2. **Review chéo:** Nhóm trưởng (`tranduy123-hue`) hoặc 1 thành viên khác review PR; chỉ merge khi GitHub Actions CI (`pytest -v`) báo **xanh toàn bộ**.
3. **Definition of Done Sprint 1:**
   - Không còn dùng `InMemoryRepository` làm kho chính ở runtime; toàn bộ API đọc/ghi chung một SQLite database (`DatabaseManager`).
   - Toàn bộ test của 4 thành viên đều nằm trong `tests/` và chạy qua lệnh duy nhất `pytest` không lỗi, không skip.
   - Chạy được `uvicorn app.main:app --reload` và mở trình duyệt tại `http://127.0.0.1:8000` thực hiện trọn vẹn kịch bản demo US1 → US4.
   - Tất cả task Sprint 1 trên Jira (`DKMH-5..DKMH-8` và các task thực thi Sprint 1) chuyển sang `Done`.
