/**
 * Cấu hình khung học kỳ và danh mục rỗng (sẵn sàng kết nối API thật ở Sprint 2).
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

export const FACULTIES = [];
export const LECTURERS = [];
export const STUDENTS = [];
export const COURSES = [];
export const SHIFTS = [];
export const INITIAL_REGISTRATIONS = [];
