/**
 * Dữ liệu mẫu và định nghĩa các tập thực thể cho hệ thống Đăng ký học phần (DKMH-16-minimal-web-ui)
 * Các tập thực thể:
 *  - Khoa (maKhoa, tenKhoa)
 *  - Giảng viên (maGV, tenGV, maKhoa)
 *  - Sinh viên (maSV, tenSV, lop, maKhoa)
 *  - Môn học (maMH, tenMH, loaiHocPhan: Đại cương | Chuyên ngành | Nghiệp vụ, soTinChi, soTietLT, soTietTH, coThucHanh, maKhoa)
 *  - Ca học (maCa, maMH, maGV, siSoToiDa, tuanBatDau, tuanKetThuc, buoiHoc: [{ loai, thu, tietBatDau, soTiet, maPhong }])
 */

export const SEMESTER_CONFIG = {
  heDaoTao: 'Đại học (Tín chỉ)',
  namHoc: '2026-2027',
  hocKy: 1,
  ngayBatDauHocKy: '2026-09-07', // Thứ 2 của Tuần 1
  tongSoTuan: 15,
  thoiGianDangKy: '24-08-2026 00:00:00 đến 29-08-2026 00:00:00',
  thoiGianDongHocPhi: '03-09-2026 00:00:00 đến 09-10-2026 00:00:00',
  noiDongHocPhi: 'trực tuyến',
  soTinChiToiDa: 24,
  choPhepTrungTKB: false,
  kiemTraTienQuyet: false,
  hienThiHocPhi: false,
};

export const PERIOD_SLOTS = [
  { tiet: 1, session: 'sang', label: 'Tiết 1', time: '07:00 - 07:50' },
  { tiet: 2, session: 'sang', label: 'Tiết 2', time: '08:00 - 08:50' },
  { tiet: 3, session: 'sang', label: 'Tiết 3', time: '09:00 - 09:50' },
  { tiet: 4, session: 'sang', label: 'Tiết 4', time: '10:00 - 10:50' },
  { tiet: 5, session: 'sang', label: 'Tiết 5', time: '11:00 - 11:50' },
  { tiet: 6, session: 'chieu', label: 'Tiết 6', time: '13:00 - 13:50' },
  { tiet: 7, session: 'chieu', label: 'Tiết 7', time: '14:00 - 14:50' },
  { tiet: 8, session: 'chieu', label: 'Tiết 8', time: '15:00 - 15:50' },
  { tiet: 9, session: 'chieu', label: 'Tiết 9', time: '16:00 - 16:50' },
  { tiet: 10, session: 'toi', label: 'Tiết 10', time: '18:00 - 18:50' },
  { tiet: 11, session: 'toi', label: 'Tiết 11', time: '19:00 - 19:50' },
  { tiet: 12, session: 'toi', label: 'Tiết 12', time: '20:00 - 20:50' },
];

export const DAYS_OF_WEEK = [
  { thu: 2, label: 'Thứ 2', short: 'T2' },
  { thu: 3, label: 'Thứ 3', short: 'T3' },
  { thu: 4, label: 'Thứ 4', short: 'T4' },
  { thu: 5, label: 'Thứ 5', short: 'T5' },
  { thu: 6, label: 'Thứ 6', short: 'T6' },
  { thu: 7, label: 'Thứ 7', short: 'T7' },
  { thu: 8, label: 'Chủ nhật', short: 'CN' },
];

export const FACULTIES = [
  { maKhoa: 'CNTT', tenKhoa: 'Khoa Công nghệ Thông tin' },
  { maKhoa: 'KHCB', tenKhoa: 'Khoa Khoa học Cơ bản' },
  { maKhoa: 'KT', tenKhoa: 'Khoa Kinh tế & Quản trị' },
  { maKhoa: 'NN', tenKhoa: 'Khoa Ngoại ngữ' },
];

export const LECTURERS = [
  { maGV: 'GV001', tenGV: 'TS. Nguyễn Văn An', maKhoa: 'CNTT' },
  { maGV: 'GV002', tenGV: 'ThS. Trần Thị Bích', maKhoa: 'CNTT' },
  { maGV: 'GV003', tenGV: 'TS. Lê Minh Quân', maKhoa: 'CNTT' },
  { maGV: 'GV004', tenGV: 'ThS. Phạm Ngọc Huy', maKhoa: 'CNTT' },
  { maGV: 'GV005', tenGV: 'PGS.TS. Hoàng Thanh Tùng', maKhoa: 'KHCB' },
  { maGV: 'GV006', tenGV: 'ThS. Đặng Thu Hà', maKhoa: 'KHCB' },
  { maGV: 'GV007', tenGV: 'TS. Vũ Quốc Khánh', maKhoa: 'KT' },
  { maGV: 'GV008', tenGV: 'ThS. Bùi Thị Mai', maKhoa: 'KT' },
  { maGV: 'GV009', tenGV: 'ThS. Võ Lan Phương', maKhoa: 'NN' },
  { maGV: 'GV010', tenGV: 'TS. Ngô Đức Thịnh', maKhoa: 'NN' },
];

export const STUDENTS = [
  { maSV: '26110001', tenSV: 'Phan Thanh Thịnh', lop: 'D26CNTT01', maKhoa: 'CNTT' },
  { maSV: '26110002', tenSV: 'Nguyễn Minh Anh', lop: 'D26CNTT01', maKhoa: 'CNTT' },
  { maSV: '26110003', tenSV: 'Trần Quốc Bảo', lop: 'D26CNTT02', maKhoa: 'CNTT' },
  { maSV: '26110004', tenSV: 'Lê Hoàng Nam', lop: 'D26CNTT02', maKhoa: 'CNTT' },
  { maSV: '26110005', tenSV: 'Phạm Thị Hồng Nhung', lop: 'D26KT01', maKhoa: 'KT' },
];

export const COURSES = [
  {
    maMH: 'INT1310',
    tenMH: 'Cấu trúc dữ liệu và Giải thuật',
    loaiHocPhan: 'Chuyên ngành',
    soTinChi: 3,
    soTietLT: 2,
    soTietTH: 2,
    coThucHanh: true,
    maKhoa: 'CNTT',
  },
  {
    maMH: 'INT1332',
    tenMH: 'Lập trình Web',
    loaiHocPhan: 'Chuyên ngành',
    soTinChi: 3,
    soTietLT: 2,
    soTietTH: 2,
    coThucHanh: true,
    maKhoa: 'CNTT',
  },
  {
    maMH: 'INT1319',
    tenMH: 'Cơ sở dữ liệu',
    loaiHocPhan: 'Chuyên ngành',
    soTinChi: 3,
    soTietLT: 2,
    soTietTH: 2,
    coThucHanh: true,
    maKhoa: 'CNTT',
  },
  {
    maMH: 'BAS1201',
    tenMH: 'Toán cao cấp A1',
    loaiHocPhan: 'Đại cương',
    soTinChi: 3,
    soTietLT: 3,
    soTietTH: 0,
    coThucHanh: false,
    maKhoa: 'KHCB',
  },
  {
    maMH: 'BAS1150',
    tenMH: 'Triết học Mác - Lênin',
    loaiHocPhan: 'Đại cương',
    soTinChi: 3,
    soTietLT: 3,
    soTietTH: 0,
    coThucHanh: false,
    maKhoa: 'KHCB',
  },
  {
    maMH: 'ENG1102',
    tenMH: 'Tiếng Anh giao tiếp học thuật',
    loaiHocPhan: 'Đại cương',
    soTinChi: 2,
    soTietLT: 2,
    soTietTH: 0,
    coThucHanh: false,
    maKhoa: 'NN',
  },
  {
    maMH: 'BUS1205',
    tenMH: 'Kỹ năng giao tiếp & Làm việc nhóm',
    loaiHocPhan: 'Nghiệp vụ',
    soTinChi: 2,
    soTietLT: 2,
    soTietTH: 0,
    coThucHanh: false,
    maKhoa: 'KT',
  },
  {
    maMH: 'BUS1310',
    tenMH: 'Quản trị dự án Công nghệ thông tin',
    loaiHocPhan: 'Nghiệp vụ',
    soTinChi: 3,
    soTietLT: 2,
    soTietTH: 2,
    coThucHanh: true,
    maKhoa: 'KT',
  },
];

/**
 * Mỗi ca học tương ứng 1 giảng viên giảng dạy môn đó theo ngày dạy đăng ký,
 * có mã phòng học riêng cho từng buổi (Lý thuyết / Thực hành) và giới hạn sĩ số.
 */
export const SHIFTS = [
  // INT1310 - Cấu trúc dữ liệu và Giải thuật (3 TC: 2 LT + 2 TH)
  {
    maCa: 'CA-INT1310-01',
    maMH: 'INT1310',
    maGV: 'GV001',
    siSoToiDa: 3, // Cố tình đặt nhỏ để dễ kiểm thử trạng thái "Đã đầy"
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 2, tietBatDau: 1, soTiet: 2, maPhong: 'A1-201' },
      { loai: 'TH', thu: 4, tietBatDau: 6, soTiet: 2, maPhong: 'PM-301' },
    ],
  },
  {
    maCa: 'CA-INT1310-02',
    maMH: 'INT1310',
    maGV: 'GV001',
    siSoToiDa: 40,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 3, tietBatDau: 3, soTiet: 2, maPhong: 'A1-205' },
      { loai: 'TH', thu: 5, tietBatDau: 8, soTiet: 2, maPhong: 'PM-302' },
    ],
  },
  {
    maCa: 'CA-INT1310-03',
    maMH: 'INT1310',
    maGV: 'GV003',
    siSoToiDa: 35,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 5, tietBatDau: 1, soTiet: 2, maPhong: 'B2-104' },
      { loai: 'TH', thu: 6, tietBatDau: 10, soTiet: 2, maPhong: 'PM-305' },
    ],
  },

  // INT1332 - Lập trình Web (3 TC: 2 LT + 2 TH)
  {
    maCa: 'CA-INT1332-01',
    maMH: 'INT1332',
    maGV: 'GV002',
    siSoToiDa: 4,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 2, tietBatDau: 6, soTiet: 2, maPhong: 'A2-102' },
      { loai: 'TH', thu: 4, tietBatDau: 10, soTiet: 2, maPhong: 'PM-204' },
    ],
  },
  {
    maCa: 'CA-INT1332-02',
    maMH: 'INT1332',
    maGV: 'GV004',
    siSoToiDa: 30,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 4, tietBatDau: 1, soTiet: 2, maPhong: 'A2-301' },
      { loai: 'TH', thu: 6, tietBatDau: 6, soTiet: 2, maPhong: 'PM-208' },
    ],
  },
  {
    maCa: 'CA-INT1332-03',
    maMH: 'INT1332',
    maGV: 'GV002',
    siSoToiDa: 30,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 6, tietBatDau: 3, soTiet: 2, maPhong: 'A2-105' },
      { loai: 'TH', thu: 7, tietBatDau: 6, soTiet: 2, maPhong: 'PM-201' },
    ],
  },

  // INT1319 - Cơ sở dữ liệu (3 TC: 2 LT + 2 TH)
  {
    maCa: 'CA-INT1319-01',
    maMH: 'INT1319',
    maGV: 'GV003',
    siSoToiDa: 35,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 3, tietBatDau: 1, soTiet: 2, maPhong: 'B1-202' },
      { loai: 'TH', thu: 5, tietBatDau: 6, soTiet: 2, maPhong: 'PM-103' },
    ],
  },
  {
    maCa: 'CA-INT1319-02',
    maMH: 'INT1319',
    maGV: 'GV004',
    siSoToiDa: 3, // Đã đầy
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 2, tietBatDau: 3, soTiet: 2, maPhong: 'B1-206' },
      { loai: 'TH', thu: 4, tietBatDau: 8, soTiet: 2, maPhong: 'PM-105' },
    ],
  },

  // BAS1201 - Toán cao cấp A1 (3 TC: 3 LT, chỉ Lý thuyết)
  {
    maCa: 'CA-BAS1201-01',
    maMH: 'BAS1201',
    maGV: 'GV005',
    siSoToiDa: 50,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 2, tietBatDau: 3, soTiet: 3, maPhong: 'C1-101' },
    ],
  },
  {
    maCa: 'CA-BAS1201-02',
    maMH: 'BAS1201',
    maGV: 'GV006',
    siSoToiDa: 45,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 5, tietBatDau: 6, soTiet: 3, maPhong: 'C1-104' },
    ],
  },

  // BAS1150 - Triết học Mác - Lênin (3 TC: 3 LT, chỉ Lý thuyết)
  {
    maCa: 'CA-BAS1150-01',
    maMH: 'BAS1150',
    maGV: 'GV005',
    siSoToiDa: 60,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 4, tietBatDau: 3, soTiet: 3, maPhong: 'H1-401' },
    ],
  },
  {
    maCa: 'CA-BAS1150-02',
    maMH: 'BAS1150',
    maGV: 'GV006',
    siSoToiDa: 55,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 7, tietBatDau: 1, soTiet: 3, maPhong: 'H1-402' },
    ],
  },

  // ENG1102 - Tiếng Anh giao tiếp học thuật (2 TC: 2 LT)
  {
    maCa: 'CA-ENG1102-01',
    maMH: 'ENG1102',
    maGV: 'GV009',
    siSoToiDa: 25,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 3, tietBatDau: 10, soTiet: 2, maPhong: 'N2-201' },
    ],
  },
  {
    maCa: 'CA-ENG1102-02',
    maMH: 'ENG1102',
    maGV: 'GV010',
    siSoToiDa: 25,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 6, tietBatDau: 1, soTiet: 2, maPhong: 'N2-204' },
    ],
  },

  // BUS1205 - Kỹ năng giao tiếp & Làm việc nhóm (2 TC: 2 LT, Nghiệp vụ)
  {
    maCa: 'CA-BUS1205-01',
    maMH: 'BUS1205',
    maGV: 'GV007',
    siSoToiDa: 40,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 5, tietBatDau: 10, soTiet: 2, maPhong: 'K1-302' },
    ],
  },
  {
    maCa: 'CA-BUS1205-02',
    maMH: 'BUS1205',
    maGV: 'GV008',
    siSoToiDa: 40,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 7, tietBatDau: 6, soTiet: 2, maPhong: 'K1-305' },
    ],
  },

  // BUS1310 - Quản trị dự án CNTT (3 TC: 2 LT + 2 TH, Nghiệp vụ)
  {
    maCa: 'CA-BUS1310-01',
    maMH: 'BUS1310',
    maGV: 'GV007',
    siSoToiDa: 35,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 3, tietBatDau: 6, soTiet: 2, maPhong: 'K2-101' },
      { loai: 'TH', thu: 6, tietBatDau: 8, soTiet: 2, maPhong: 'PM-401' },
    ],
  },
  {
    maCa: 'CA-BUS1310-02',
    maMH: 'BUS1310',
    maGV: 'GV008',
    siSoToiDa: 35,
    tuanBatDau: 1,
    tuanKetThuc: 15,
    buoiHoc: [
      { loai: 'LT', thu: 2, tietBatDau: 10, soTiet: 2, maPhong: 'K2-105' },
      { loai: 'TH', thu: 7, tietBatDau: 10, soTiet: 2, maPhong: 'PM-402' },
    ],
  },
];

/**
 * Danh sách đăng ký ban đầu:
 * - Ca CA-INT1310-01 đã đủ 3/3 sinh viên (Nguyễn Minh Anh, Trần Quốc Bảo, Lê Hoàng Nam)
 * - Ca CA-INT1319-02 đã đủ 3/3 sinh viên
 * - Sinh viên mặc định Phan Thanh Thịnh (26110001) chưa đăng ký học phần nào để tự thao tác đăng ký
 */
export const INITIAL_REGISTRATIONS = [
  // Ca CA-INT1310-01 full (3/3)
  { maSV: '26110002', maCa: 'CA-INT1310-01', registeredAt: '2026-08-24T08:15:00' },
  { maSV: '26110003', maCa: 'CA-INT1310-01', registeredAt: '2026-08-24T08:18:00' },
  { maSV: '26110004', maCa: 'CA-INT1310-01', registeredAt: '2026-08-24T08:25:00' },

  // Ca CA-INT1319-02 full (3/3)
  { maSV: '26110002', maCa: 'CA-INT1319-02', registeredAt: '2026-08-24T08:30:00' },
  { maSV: '26110003', maCa: 'CA-INT1319-02', registeredAt: '2026-08-24T08:35:00' },
  { maSV: '26110005', maCa: 'CA-INT1319-02', registeredAt: '2026-08-24T08:40:00' },

  // Các đăng ký của sinh viên khác để thể hiện "mỗi giảng viên có nhiều SV theo học"
  { maSV: '26110002', maCa: 'CA-INT1332-01', registeredAt: '2026-08-24T09:00:00' },
  { maSV: '26110003', maCa: 'CA-INT1332-01', registeredAt: '2026-08-24T09:05:00' },
  { maSV: '26110004', maCa: 'CA-BAS1201-01', registeredAt: '2026-08-24T09:10:00' },
  { maSV: '26110005', maCa: 'CA-BUS1205-01', registeredAt: '2026-08-24T09:12:00' },
];
