import {
  SEMESTER_CONFIG,
  FACULTIES,
  LECTURERS,
  STUDENTS,
  COURSES,
  SHIFTS,
  INITIAL_REGISTRATIONS,
  DAYS_OF_WEEK,
} from './data.js';

const STORAGE_KEY = 'dkmh16_state_v2';

const facultyMap = new Map(FACULTIES.map((f) => [f.maKhoa, f]));
const lecturerMap = new Map(LECTURERS.map((l) => [l.maGV, l]));
const studentMap = new Map(STUDENTS.map((s) => [s.maSV, s]));
const courseMap = new Map(COURSES.map((c) => [c.maMH, c]));
const shiftMap = new Map(SHIFTS.map((sh) => [sh.maCa, sh]));

function cloneInitialState() {
  return {
    currentStudentId: STUDENTS[0].maSV,
    registrations: INITIAL_REGISTRATIONS.map((r) => ({ ...r })),
  };
}

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return cloneInitialState();
    const parsed = JSON.parse(raw);
    if (!parsed || !Array.isArray(parsed.registrations) || !studentMap.has(parsed.currentStudentId)) {
      return cloneInitialState();
    }
    return parsed;
  } catch {
    return cloneInitialState();
  }
}

let state = loadState();
const listeners = new Set();

function saveState() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Bỏ qua lỗi quota nếu chạy ở chế độ ẩn danh hạn chế storage
  }
}

function notify() {
  saveState();
  listeners.forEach((fn) => fn());
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function resetDemoData() {
  state = cloneInitialState();
  notify();
}

export function setCurrentStudent(maSV) {
  if (!studentMap.has(maSV)) return;
  state.currentStudentId = maSV;
  notify();
}

export function getCurrentStudent() {
  return studentMap.get(state.currentStudentId) || STUDENTS[0];
}

export function getFaculty(maKhoa) {
  return facultyMap.get(maKhoa);
}

export function getLecturer(maGV) {
  return lecturerMap.get(maGV);
}

export function getCourse(maMH) {
  return courseMap.get(maMH);
}

export function getShift(maCa) {
  return shiftMap.get(maCa);
}

export function getAllRegistrations() {
  return state.registrations;
}

export function getShiftEnrolledStudents(maCa) {
  return state.registrations
    .filter((r) => r.maCa === maCa)
    .map((r) => ({
      ...studentMap.get(r.maSV),
      registeredAt: r.registeredAt,
    }))
    .filter((s) => Boolean(s && s.maSV));
}

export function getStudentRegistrations(maSV = state.currentStudentId) {
  return state.registrations
    .filter((r) => r.maSV === maSV)
    .map((r) => {
      const shift = shiftMap.get(r.maCa);
      const course = shift ? courseMap.get(shift.maMH) : null;
      const lecturer = shift ? lecturerMap.get(shift.maGV) : null;
      return {
        ...r,
        shift,
        course,
        lecturer,
      };
    })
    .filter((item) => item.shift && item.course && item.lecturer);
}

export function getStudentTotalCredits(maSV = state.currentStudentId) {
  return getStudentRegistrations(maSV).reduce((sum, item) => sum + item.course.soTinChi, 0);
}

export function getStudentCourseRegistration(maMH, maSV = state.currentStudentId) {
  return getStudentRegistrations(maSV).find((item) => item.course.maMH === maMH) || null;
}

export function getSessionName(tiet) {
  if (tiet >= 1 && tiet <= 5) return 'Buổi sáng';
  if (tiet >= 6 && tiet <= 9) return 'Buổi chiều';
  return 'Buổi tối';
}

export function getDayLabel(thu) {
  return DAYS_OF_WEEK.find((d) => d.thu === thu)?.label || `Thứ ${thu}`;
}

export function formatPeriodsRange(tietBatDau, soTiet) {
  const tietKetThuc = tietBatDau + soTiet - 1;
  return tietBatDau === tietKetThuc ? `Tiết ${tietBatDau}` : `Tiết ${tietBatDau}–${tietKetThuc}`;
}

function rangesOverlap(startA, lenA, startB, lenB) {
  const endA = startA + lenA - 1;
  const endB = startB + lenB - 1;
  return startA <= endB && startB <= endA;
}

function weeksOverlap(shiftA, shiftB) {
  return shiftA.tuanBatDau <= shiftB.tuanKetThuc && shiftB.tuanBatDau <= shiftA.tuanKetThuc;
}

/**
 * Kiểm tra trùng lịch giữa ca học mục tiêu và các ca sinh viên đã đăng ký.
 */
export function findScheduleConflict(targetShift, maSV = state.currentStudentId) {
  if (SEMESTER_CONFIG.choPhepTrungTKB) return null;

  const existing = getStudentRegistrations(maSV);
  for (const reg of existing) {
    // Bỏ qua nếu đang so sánh chính môn đó (rule 1 môn 1 ca xử lý riêng)
    if (reg.course.maMH === targetShift.maMH) continue;
    if (!weeksOverlap(targetShift, reg.shift)) continue;

    for (const bNew of targetShift.buoiHoc) {
      for (const bOld of reg.shift.buoiHoc) {
        if (
          bNew.thu === bOld.thu &&
          rangesOverlap(bNew.tietBatDau, bNew.soTiet, bOld.tietBatDau, bOld.soTiet)
        ) {
          return {
            conflictCourse: reg.course,
            conflictShift: reg.shift,
            conflictSession: bOld,
            newSession: bNew,
          };
        }
      }
    }
  }
  return null;
}

/**
 * Đánh giá điều kiện đăng ký 1 ca học cho sinh viên hiện tại.
 */
export function evaluateShiftRegistration(maCa, maSV = state.currentStudentId) {
  const shift = shiftMap.get(maCa);
  if (!shift) {
    return { allowed: false, code: 'NOT_FOUND', reason: 'Không tìm thấy ca học.' };
  }
  const course = courseMap.get(shift.maMH);
  const existingForCourse = getStudentCourseRegistration(course.maMH, maSV);

  if (existingForCourse && existingForCourse.shift.maCa === maCa) {
    return { allowed: false, code: 'ALREADY_THIS_SHIFT', reason: 'Bạn đã đăng ký ca học này.' };
  }

  if (existingForCourse && existingForCourse.shift.maCa !== maCa) {
    return {
      allowed: false,
      code: 'ALREADY_OTHER_SHIFT',
      reason: `Mỗi môn chỉ được đăng ký 1 giảng viên và 1 ca học (đang ĐK ${existingForCourse.shift.maCa} - ${existingForCourse.lecturer.tenGV}). Hãy hủy ca cũ nếu muốn đổi.`,
    };
  }

  const enrolled = getShiftEnrolledStudents(maCa).length;
  if (enrolled >= shift.siSoToiDa) {
    return {
      allowed: false,
      code: 'FULL',
      reason: `Ca học đã đầy (${enrolled}/${shift.siSoToiDa} SV). Vui lòng chọn ca học hoặc giảng viên khác.`,
    };
  }

  const currentCredits = getStudentTotalCredits(maSV);
  if (currentCredits + course.soTinChi > SEMESTER_CONFIG.soTinChiToiDa) {
    return {
      allowed: false,
      code: 'MAX_CREDITS',
      reason: `Vượt quá số tín chỉ tối đa (${currentCredits} + ${course.soTinChi} > ${SEMESTER_CONFIG.soTinChiToiDa} TC).`,
    };
  }

  const conflict = findScheduleConflict(shift, maSV);
  if (conflict) {
    return {
      allowed: false,
      code: 'CONFLICT',
      reason: `Trùng thời khóa biểu với ${conflict.conflictCourse.maMH} - ${conflict.conflictCourse.tenMH} (${getDayLabel(conflict.conflictSession.thu)}, ${formatPeriodsRange(conflict.conflictSession.tietBatDau, conflict.conflictSession.soTiet)}).`,
    };
  }

  return { allowed: true, code: 'OK', reason: '' };
}

export function registerShift(maCa, maSV = state.currentStudentId) {
  const check = evaluateShiftRegistration(maCa, maSV);
  if (!check.allowed) {
    return { ok: false, message: check.reason };
  }
  state.registrations.push({
    maSV,
    maCa,
    registeredAt: new Date().toISOString(),
  });
  notify();
  const shift = shiftMap.get(maCa);
  const course = courseMap.get(shift.maMH);
  const lecturer = lecturerMap.get(shift.maGV);
  return {
    ok: true,
    message: `Đăng ký thành công ${course.maMH} - ${course.tenMH} (${maCa}, GV: ${lecturer.tenGV}).`,
  };
}

export function unregisterShift(maCa, maSV = state.currentStudentId) {
  const idx = state.registrations.findIndex((r) => r.maSV === maSV && r.maCa === maCa);
  if (idx === -1) {
    return { ok: false, message: 'Không tìm thấy đăng ký để hủy.' };
  }
  const shift = shiftMap.get(maCa);
  const course = shift ? courseMap.get(shift.maMH) : null;
  state.registrations.splice(idx, 1);
  notify();
  return {
    ok: true,
    message: course
      ? `Đã hủy đăng ký học phần ${course.maMH} - ${course.tenMH} (${maCa}).`
      : `Đã hủy ca học ${maCa}.`,
  };
}

/**
 * Tính danh sách 7 ngày (Thứ 2 -> Chủ nhật) cho tuần học thứ `weekNumber` (1..tongSoTuan).
 */
export function getWeekDates(weekNumber) {
  const [y, m, d] = SEMESTER_CONFIG.ngayBatDauHocKy.split('-').map(Number);
  const startDate = new Date(y, m - 1, d);
  startDate.setDate(startDate.getDate() + (weekNumber - 1) * 7);

  return DAYS_OF_WEEK.map((dayObj, index) => {
    const dt = new Date(startDate);
    dt.setDate(startDate.getDate() + index);
    const dd = String(dt.getDate()).padStart(2, '0');
    const mm = String(dt.getMonth() + 1).padStart(2, '0');
    const yyyy = dt.getFullYear();
    return {
      ...dayObj,
      date: dt,
      formatted: `${dd}/${mm}/${yyyy}`,
      shortDate: `${dd}/${mm}`,
    };
  });
}
