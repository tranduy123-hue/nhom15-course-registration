# DKMH-16 Minimal Web UI

Giao diện web đăng ký học phần và thời khóa biểu cho dự án môn học **DKMH-16-minimal-web-ui**.

## Cấu trúc dự án

- `index.html` — Cấu trúc cổng thông tin đăng ký học phần.
- `css/styles.css` — Giao diện tối giản theo phong cách cổng thông tin đào tạo tín chỉ.
- `js/data.js` — Dữ liệu mẫu các tập thực thể: `Khoa`, `Giảng viên`, `Sinh viên`, `Môn học` (`Đại cương`, `Chuyên ngành`, `Nghiệp vụ`), `Ca học` (`Lý thuyết` / `Lý thuyết + Thực hành`), và đăng ký mẫu.
- `js/store.js` — Quản lý trạng thái (`localStorage`), kiểm tra ràng buộc nghiệp vụ (1 môn chỉ 1 giảng viên & 1 ca học, giới hạn sĩ số ca học, kiểm tra trùng thời khóa biểu, tối đa 24 tín chỉ) và tính toán tuần/ngày.
- `js/ui.js` & `js/app.js` — Hiển thị các màn hình: Thông tin đăng ký học phần, Đăng ký học phần và Thời khóa biểu tuần (chia 3 buổi Sáng 1–5, Chiều 6–9, Tối 10–12 với đường phân cách rõ ràng).

## Cách chạy cục bộ

```powershell
python -m http.server 8080 --directory web
```

Sau đó mở trình duyệt tại `http://localhost:8080`.
