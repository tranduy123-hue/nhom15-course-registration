# US8 – Báo cáo và xuất danh sách sinh viên theo lớp học phần

Người phụ trách: Lê Quân Bảo (DKMH-12, DKMH-22).

## 1. Nội dung báo cáo (AC8.1 – AC8.3)

Mỗi báo cáo gồm thông tin lớp (mã lớp, môn, giảng viên, học kỳ), **sĩ số / sức chứa**, **tỷ lệ lấp đầy**
và danh sách sinh viên có đăng ký còn hiệu lực (`ENROLLED` hoặc `REGISTERED`; đăng ký đã hủy bị loại,
mỗi sinh viên chỉ một dòng). Cột của bảng, CSV và XLSX giống nhau:

| STT | Mã SV | Họ tên | Lớp sinh hoạt | Email | Ngày giờ đăng ký |
|---|---|---|---|---|---|

- CSV: UTF-8 có BOM (mở bằng Excel không lỗi tiếng Việt). XLSX: dòng tiêu đề, bảng và dòng "Sĩ số: x/y".
- Ngày giờ đăng ký hiển thị theo **giờ Việt Nam (UTC+7)**; CSDL lưu UTC.
- Ô bắt đầu bằng `=`, `+`, `-`, `@` được thêm dấu `'` để chống chèn công thức khi mở bằng Excel.
- Danh sách, tổng số và sức chứa của mỗi lần xem/xuất được đọc **trong một câu SQL** nên luôn nhất quán,
  kể cả khi có đăng ký/hủy đồng thời.

## 2. Phân quyền

| Vai trò | Xem báo cáo | Tải CSV/XLSX |
|---|---|---|
| ADMIN, ACADEMIC_AFFAIR | Được | Được |
| STUDENT | 403 | 403 |
| Chưa đăng nhập / token không hợp lệ | 401 | 401 |

Phản hồi bị từ chối không chứa dữ liệu sinh viên hay tệp xuất. Thứ tự kiểm tra: xác thực (401) → quyền (403) → lớp tồn tại (404).

## 3. API (Bearer token)

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -H "Authorization: Bearer $TOKEN" localhost:8000/api/classes/TIN101.01/enrollments/report
curl -H "Authorization: Bearer $TOKEN" -o lop.csv  "localhost:8000/api/classes/TIN101.01/enrollments/export?format=csv"
curl -H "Authorization: Bearer $TOKEN" -o lop.xlsx "localhost:8000/api/classes/TIN101.01/enrollments/export?format=xlsx"
```

JSON trả về: `class_id, course_code, course_name, lecturer, semester, capacity, total, fill_rate, students[]`
(mỗi sinh viên có `index, student_id, full_name, class_group, email, registered_at`).

## 4. Giao diện web

Đăng nhập bằng ADMIN hoặc ACADEMIC_AFFAIR, mở tab **Báo cáo lớp học phần**:
chọn lớp → xem sĩ số, tỷ lệ lấp đầy, bảng sinh viên → bấm **Tải CSV** hoặc **Tải XLSX**
(tải bằng cookie đăng nhập của giao diện, đường dẫn `/web/report/export`).
Tài khoản STUDENT không thấy tab và nhận 403 nếu mở trực tiếp.

## 5. Dữ liệu mẫu và Lớp sinh hoạt

- Cột `students.class_group` (Lớp sinh hoạt) được thêm tự động cho CSDL cũ khi khởi động.
- Nạp lại dữ liệu mẫu nhiều lần không ghi đè đăng ký/hủy của người dùng; sĩ số `enrolled_count`
  được tính lại từ các đăng ký còn hiệu lực.

## 6. Kiểm thử

```bash
pytest tests/test_reporting.py tests/test_report_rbac.py tests/test_web_report.py -v
```
