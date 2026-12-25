# Hệ Thống Quản Lý Và Đăng Ký Môn Học (CRMS)
*Course Registration and Management System*

[![CI Pipeline](https://github.com/tranduy123-hue/nhom15-course-registration/actions/workflows/ci.yml/badge.svg)](https://github.com/tranduy123-hue/nhom15-course-registration/actions/workflows/ci.yml)
[![Python Version](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)](https://www.python.org/)
[![Testing](https://img.shields.io/badge/tested%20with-pytest-yellow)](https://pytest.org/)
[![Agile Scrum](https://img.shields.io/badge/methodology-Scrum-orange)](https://duygk45.atlassian.net/browse/DKMH)
[![Jira Board](https://img.shields.io/badge/Jira-DKMH%20Board-0052CC?logo=jira)](https://duygk45.atlassian.net/jira/software/c/projects/DKMH/boards/4)

---

**Demo trên máy:** [Hướng dẫn chạy web app](#chay-local) · [Tài khoản mẫu](#tai-khoan-demo) · [Kịch bản báo cáo](#kich-ban-demo)

## Giới thiệu

- **Nhóm:** 15
- **Đề tài:** Hệ thống Quản lý và Đăng ký Môn học (CRMS)
- **Mô tả:** CRMS là ứng dụng web cho sinh viên, quản trị viên và giáo vụ trong đào tạo tín chỉ. Sinh viên có thể tra cứu lớp, đăng ký hoặc hủy học phần, xem thời khóa biểu và học phí tạm tính. Hệ thống kiểm tra môn tiên quyết, trùng lịch và giới hạn tín chỉ, đồng thời giữ đúng sĩ số khi nhiều sinh viên đăng ký cùng lúc. Quản trị viên quản lý lớp và cổng đăng ký, còn quản trị viên và giáo vụ có thể xem danh sách sinh viên theo lớp và xuất CSV hoặc XLSX.
- **Công nghệ:** Python 3.11, FastAPI, Uvicorn, SQLite, HTML/CSS, JavaScript, openpyxl và pytest.
- **Link Jira:** [Dự án DKMH](https://duygk45.atlassian.net/browse/DKMH) · [Bảng Scrum](https://duygk45.atlassian.net/jira/software/c/projects/DKMH/boards/4)
- **Học phần:** Công nghệ phần mềm, Suất 2, giảng viên Long Tran.

## Thành viên

| Mã SV | Họ và tên | GitHub | Email commit | Vai trò |
|---|---|---|---|---|
| 25S1020023 | Trần Đức Duy | tranduy123-hue | 344689080+tranduy123-hue@users.noreply.github.com, tranduy123-hue@users.noreply.github.com, minecraftboyvnnguy@gmail.com | Nhóm trưởng |
| 25S1020032 | Phan Văn Hào | phanvanhao1103-create | phanvanhao1103@gmail.com | Thành viên |
| 25S1020013 | Lê Quân Bảo | lequanbaodepzai | lequanbao.depzai@gmail.com | Thành viên |
| 25S1020102 | Phan Thanh Thịnh | phanthanhthinhptt27-cmd | phanthanhthinhptt27@gmail.com | Thành viên |

## Phân công và đóng góp

| Mã SV | Họ và tên | Nhiệm vụ chính | PR tiêu biểu | Đóng góp (%) |
|---|---|---|---|---|
| 25S1020023 | Trần Đức Duy | Điều phối nhóm, thiết lập repo và CI, xác thực, đăng ký đồng thời và tích hợp Sprint 3 | [#17](https://github.com/tranduy123-hue/nhom15-course-registration/pull/17), [#30](https://github.com/tranduy123-hue/nhom15-course-registration/pull/30), [#31](https://github.com/tranduy123-hue/nhom15-course-registration/pull/31) | Chờ xác nhận |
| 25S1020032 | Phan Văn Hào | Kiến trúc và mô hình dữ liệu, tra cứu môn học, quản trị lớp và cổng đăng ký | [#2](https://github.com/tranduy123-hue/nhom15-course-registration/pull/2), [#11](https://github.com/tranduy123-hue/nhom15-course-registration/pull/11), [#28](https://github.com/tranduy123-hue/nhom15-course-registration/pull/28), [#29](https://github.com/tranduy123-hue/nhom15-course-registration/pull/29) | Chờ xác nhận |
| 25S1020013 | Lê Quân Bảo | Product Backlog, kiểm tra tiên quyết và trùng lịch, báo cáo theo lớp và xuất CSV/XLSX | [#8](https://github.com/tranduy123-hue/nhom15-course-registration/pull/8), [#18](https://github.com/tranduy123-hue/nhom15-course-registration/pull/18), [#24](https://github.com/tranduy123-hue/nhom15-course-registration/pull/24) | Chờ xác nhận |
| 25S1020102 | Phan Thanh Thịnh | Môi trường kiểm thử, hủy học phần, thời khóa biểu và học phí, giao diện sinh viên và kiểm thử E2E | [#6](https://github.com/tranduy123-hue/nhom15-course-registration/pull/6), [#7](https://github.com/tranduy123-hue/nhom15-course-registration/pull/7), [#20](https://github.com/tranduy123-hue/nhom15-course-registration/pull/20), [#32](https://github.com/tranduy123-hue/nhom15-course-registration/pull/32) | Chờ xác nhận |

**Ghi chú:** Lịch sử GitHub ghi nhận Lê Quân Bảo bổ sung bản sửa đăng nhập ở [PR #25](https://github.com/tranduy123-hue/nhom15-course-registration/pull/25). Trần Đức Duy bổ sung bản sửa tích hợp cho DKMH-23 và DKMH-24 ở [PR #30](https://github.com/tranduy123-hue/nhom15-course-registration/pull/30). Các PR được ghi theo tài khoản mở PR.

---

## Quản lý dự án theo Scrum (Jira Space `DKMH`)

- **Jira Project URL:** [https://duygk45.atlassian.net/browse/DKMH](https://duygk45.atlassian.net/browse/DKMH)
- **Jira Board URL:** [https://duygk45.atlassian.net/jira/software/c/projects/DKMH/boards/4](https://duygk45.atlassian.net/jira/software/c/projects/DKMH/boards/4)

### Sprint 0 (Khởi tạo, kiến trúc & chuẩn bị môi trường - 10 SP):
- `DKMH-1`: Setup Git Repository trên GitHub và nhóm làm việc (2 SP - Trần Đức Duy)
- `DKMH-2`: Nghiên cứu và thiết kế kiến trúc hệ thống phần mềm (3 SP - Phan Văn Hào)
- `DKMH-3`: Xây dựng và chuẩn hóa Product Backlog theo chuẩn Scrum (3 SP - Lê Quân Bảo)
- `DKMH-4`: Thiết lập môi trường phát triển local và kiểm thử baseline (2 SP - Phan Thanh Thịnh)

### Product Backlog (8 User Stories - 37 SP):
- `DKMH-5` [US1]: Đăng nhập và xác thực phân quyền (3 SP - Must have - Trần Đức Duy)
- `DKMH-6` [US2]: Tra cứu danh mục môn học và danh sách lớp mở (5 SP - Must have - Phan Văn Hào)
- `DKMH-7` [US3]: Đăng ký lớp học phần trực tuyến an toàn & tức thời (8 SP - Must have - Trần Đức Duy)
- `DKMH-8` [US4]: Tự động kiểm tra điều kiện tiên quyết & trùng lịch học (5 SP - Must have - Lê Quân Bảo)
- `DKMH-9` [US5]: Hủy môn học / Rút khỏi lớp học phần đã đăng ký (3 SP - Should have - Phan Thanh Thịnh)
- `DKMH-10` [US6]: Xem thời khóa biểu cá nhân và học phí tạm tính (3 SP - Should have - Phan Thanh Thịnh)
- `DKMH-11` [US7]: Quản lý lớp học phần và thiết lập sĩ số tối đa (5 SP - Should have - Phan Văn Hào)
- `DKMH-12` [US8]: Báo cáo và xuất danh sách sinh viên theo lớp (5 SP - Could have - Lê Quân Bảo)

---

## Cấu trúc dự án

- `app/main.py`: ứng dụng FastAPI hợp nhất, phục vụ cả API (`/api/*`) và giao diện web.
- `app/web_ui.py`, `app/web_report.py`, `app/web_admin.py`: giao diện web dựng từ server, đăng nhập bằng cookie. Các tab: Thông tin, Đăng ký, Thời khóa biểu, Báo cáo (US8), Quản trị (US7).
- `web/css/styles.css`, `web/js/admin.js`: CSS và JS của giao diện. `admin.js` gọi `/api/admin/*` bằng Bearer token ADMIN; không dùng tài nguyên bên ngoài.
- `src/api/`, `src/services/`: phân quyền, quản trị lớp, đăng ký, hủy, học phí, SQLite.
- `tests/`: kiểm thử pytest, gồm race condition nhiều kết nối SQLite.

---

<a id="chay-local"></a>

## Cài đặt và chạy

Chuẩn bị **Git** và **Python 3.11** (phiên bản dùng trong CI). Cài thư viện lần đầu khi có Internet. Khi đã cài, có thể chạy và demo trên localhost khi mất mạng.

### 1. Lấy mã nguồn

```text
git clone https://github.com/tranduy123-hue/nhom15-course-registration.git
cd nhom15-course-registration
```

Nếu đã có repo, mở thư mục gốc, lên nhánh `main` và cập nhật bằng `git pull --ff-only origin main` trước khi demo.

### 2. Cài thư viện và chạy server

**Windows (PowerShell)**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:CRMS_AUTO_SEED = "1"
$env:CRMS_DB_PATH = "course_registration_demo.db"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Nếu máy không có lệnh `py`, dùng `python -m venv .venv` sau khi kiểm tra `python --version` là 3.11.

**macOS/Linux**

```bash
python3.11 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
export CRMS_AUTO_SEED=1
export CRMS_DB_PATH=course_registration_demo.db
./.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

SQLite tự tạo tệp cơ sở dữ liệu khi server khởi động. Biến `CRMS_AUTO_SEED=1` nạp dữ liệu và tài khoản mẫu vào tệp demo. Không cần chạy script SQL riêng.

### 3. Mở ứng dụng

- Web app: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- Tài liệu API: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- Giữ terminal chạy trong lúc báo cáo. Nhấn `Ctrl+C` để dừng. Lần sau chỉ cần đặt lại hai biến môi trường và chạy lệnh Uvicorn.
- Nếu cổng `8000` đã được dùng, thay bằng `--port 8001` và mở [http://127.0.0.1:8001/](http://127.0.0.1:8001/).
- Muốn demo lại từ dữ liệu mẫu sạch, dừng server và đặt `CRMS_DB_PATH` thành tên tệp mới, ví dụ `course_registration_demo_2.db`. Giữ `CRMS_AUTO_SEED=1`.

Để chạy kiểm thử, mở terminal khác tại thư mục gốc và chạy `.\.venv\Scripts\python.exe -m pytest -q` trên Windows hoặc `./.venv/bin/python -m pytest -q` trên macOS/Linux.

<a id="tai-khoan-demo"></a>

### Tài khoản mẫu (chỉ dùng khi chạy local)

| Vai trò | Tên đăng nhập | Mật khẩu |
|---|---|---|
| Sinh viên 1 | `25s1020032` | `student123` |
| Sinh viên 2 | `25s1020045` | `student123` |
| ADMIN | `admin` | `admin123` |
| ACADEMIC_AFFAIR | `giaovu` | `giaovu123` |

### API US1–US8

| US | Method và đường dẫn | Quyền |
|---|---|---|
| US1 | `POST /api/auth/login`, `GET /api/auth/me` | Công khai / đã đăng nhập |
| US1 | `POST /api/auth/register` | Công khai; gán vai trò hoặc mã SV cần ADMIN |
| US2 | `GET /api/courses`, `GET /api/sections`, `GET /api/sections/{id}` | Công khai |
| US3 | `POST /api/enrollments`, `POST /api/registrations` | Sinh viên đó, ADMIN |
| US4 | `POST /api/enrollments/validate` | Sinh viên đó, ADMIN |
| US5 | `DELETE /api/enrollments/{section_id}?student_id=` | Sinh viên đó, ADMIN |
| US6 | `GET /api/students`, `GET /api/students/{id}/schedule-tuition` | Sinh viên đó, ADMIN |
| US7 | `GET`, `POST /api/admin/sections` | ADMIN |
| US7 | `PUT`/`PATCH /api/admin/sections/{id}` (body bắt buộc có `version`) | ADMIN |
| US7 | `DELETE /api/admin/sections/{id}?version=` | ADMIN |
| US7 | `GET`, `PUT /api/admin/registration-window` | ADMIN |
| US8 | `GET /api/classes/{code}/enrollments/report` và `/export?format=csv\|xlsx` | ADMIN, ACADEMIC_AFFAIR |

Giao diện web (cookie đăng nhập):

| Đường dẫn | Quyền |
|---|---|
| `GET /` và `POST /web/login`, `/web/register`, `/web/logout` | Công khai |
| `GET /?tab=info\|register\|timetable` | Sinh viên chỉ thấy hồ sơ của mình; ADMIN xem mọi sinh viên |
| `POST /web/enroll`, `/web/cancel` | Sinh viên đó, ADMIN (bắt buộc đăng nhập) |
| `GET /?tab=report`, `GET /web/report/export` | ADMIN, ACADEMIC_AFFAIR |
| `GET /?tab=admin` (JS gọi `/api/admin/*` bằng Bearer token) | ADMIN |

Sửa/xóa lớp trả `409` nếu `version` đã cũ hoặc lớp đang có đăng ký. Xóa là xóa mềm: lịch sử được giữ và mã lớp không dùng lại được.

<a id="kich-ban-demo"></a>

### Kịch bản báo cáo nhanh

1. **Sinh viên.** Đăng nhập bằng `25s1020045`, mở **Đăng ký học phần**, tìm `TIN101.01` và đăng ký. Trên dữ liệu mẫu mới, sĩ số tăng từ `0/45` lên `1/45`. Mở **Thời khóa biểu** để xem lớp vừa đăng ký và dùng `Ctrl+P` để xem trước bản in.
2. **Quản trị.** Đăng xuất, đăng nhập bằng `admin` và mở **Quản trị (Admin)**. Có thể tạo lớp thử `TIN101.QA` cho môn TIN101, Thứ 5, tiết 7–9, phòng QA101, sĩ số tối đa 12. Sửa phòng rồi xóa lớp thử. Bỏ chọn **Cho phép đăng ký và hủy**, sau đó lưu cổng.
3. **Kiểm tra cổng đóng.** Đăng nhập lại bằng tài khoản sinh viên ở bước 1 và thử hủy `TIN101.01`. Web báo cổng đang đóng. Dùng tài khoản Admin bật lại cổng, rồi dùng tài khoản sinh viên hủy lớp. Sĩ số trở về `0/45`.
4. **Giáo vụ.** Đăng xuất, đăng nhập bằng `giaovu`, mở **Báo cáo lớp học phần** và chọn `TIN202.01` để xem danh sách mẫu. Tải CSV hoặc XLSX ngay trên web. Vai trò Giáo vụ không có tab Quản trị.

---

## Quy trình Gitflow và quy ước commit

- **Nhánh chính (`main`):** Chứa mã nguồn ổn định, luôn vượt qua kiểm thử CI.
- **Nhánh tính năng (`feature/`):** Mỗi thành viên tạo nhánh riêng tương ứng với mã task Jira:
  - Cú pháp: `feature/DKMH-<mã_task>-<tên_task>` (Ví dụ: `feature/DKMH-2-architecture-db`).
- **Quy chuẩn thông điệp commit (Commit Message Convention):**
  - Cú pháp: `[DKMH-X] <loại>: <mô tả ngắn gọn>`
  - Ví dụ:
    - `[DKMH-1] chore: setup project skeleton, CI workflow, and team documentation`
    - `[DKMH-5] feat: implement secure authentication and role-based authorization service`
    - `[DKMH-7] feat: implement atomic course registration engine with capacity protection`
- **Quy trình đóng góp (Pull Request):**
  - Đẩy nhánh lên GitHub: `git push origin feature/DKMH-X-...`
  - Mở Pull Request vào nhánh `main`.
  - Yêu cầu ít nhất 1 thành viên khác review và phê duyệt (Approve) trước khi merge.
