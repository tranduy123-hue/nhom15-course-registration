import { SEMESTER_CONFIG, DAYS_OF_WEEK } from './data.js';

const AUTH_TOKEN_KEY = 'dkmh_auth_token';
const AUTH_USER_KEY = 'dkmh_auth_user';

let state = {
  authToken: localStorage.getItem(AUTH_TOKEN_KEY) || null,
  authUser: (() => {
    try {
      const raw = localStorage.getItem(AUTH_USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  })(),
  currentStudentId: null,
  students: [],
  courses: [],
  sections: [],
  scheduleSummary: {
    total_courses: 0,
    total_credits: 0,
    estimated_tuition: 0,
    items: [],
  },
  apiError: null,
  loading: false,
};

const listeners = new Set();

function notify() {
  listeners.forEach((fn) => fn());
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function normalizeList(payload) {
  if (Array.isArray(payload)) return payload;
  if (payload && Array.isArray(payload.items)) return payload.items;
  return [];
}

async function fetchJson(url, options = {}) {
  const authHeader = state.authToken ? { Authorization: `Bearer ${state.authToken}` } : {};
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...authHeader, ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : data.detail?.message || res.statusText;
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return data;
}

export async function loadFromApi() {
  state.loading = true;
  state.apiError = null;
  notify();

  try {
    const [studentsRaw, coursesRaw, sectionsRaw] = await Promise.all([
      fetchJson('/api/students'),
      fetchJson('/api/courses'),
      fetchJson('/api/sections'),
    ]);

    state.students = normalizeList(studentsRaw).map((s) => ({
      id: s.id,
      maSV: s.student_code,
      tenSV: s.full_name,
      lop: s.major ? `${s.major}${s.academic_year || ''}` : '---',
      maKhoa: s.major || '---',
      email: s.email || '',
    }));

    if (
      state.students.length > 0 &&
      !state.students.some((s) => s.id === state.currentStudentId)
    ) {
      state.currentStudentId = state.students[0].id;
    }

    state.courses = normalizeList(coursesRaw).map((c) => ({
      id: c.id,
      maMH: c.course_code,
      tenMH: c.course_name,
      loaiHocPhan: 'Chuyên ngành',
      soTinChi: c.credits,
      soTietLT: c.credits,
      soTietTH: 0,
      coThucHanh: false,
      maKhoa: c.department || '---',
    }));

    state.sections = normalizeList(sectionsRaw).map((sec) => {
      const startP = Number(sec.start_period || 1);
      const endP = Number(sec.end_period || startP);
      const soTiet = Math.max(1, endP - startP + 1);
      return {
        id: sec.section_id ?? sec.id,
        maCa: sec.section_code,
        courseId: sec.course_id,
        maMH: sec.course_code,
        tenGV: sec.lecturer || 'Chưa phân công',
        maGV: sec.lecturer || 'GV',
        siSoToiDa: Number(sec.max_capacity || 0),
        enrolledCount: Number(sec.enrolled_count || 0),
        remainingSlots: Number(sec.remaining_slots ?? Math.max(0, (sec.max_capacity || 0) - (sec.enrolled_count || 0))),
        status: sec.status || 'OPEN',
        tuanBatDau: 1,
        tuanKetThuc: SEMESTER_CONFIG.tongSoTuan,
        buoiHoc: [
          {
            loai: 'LT',
            thu: Number(sec.day_of_week || 2),
            tietBatDau: startP,
            soTiet,
            maPhong: sec.room || '---',
          },
        ],
      };
    });

    await refreshScheduleTuition();
  } catch (err) {
    state.apiError = err.message || 'Không kết nối được máy chủ API.';
  } finally {
    state.loading = false;
    notify();
  }
}

export async function refreshScheduleTuition() {
  if (!state.currentStudentId) {
    state.scheduleSummary = { total_courses: 0, total_credits: 0, estimated_tuition: 0, items: [] };
    return;
  }
  const summary = await fetchJson(`/api/students/${state.currentStudentId}/schedule-tuition`);
  state.scheduleSummary = summary;
}

export async function setCurrentStudent(studentId) {
  const numId = Number(studentId);
  if (!state.students.some((s) => s.id === numId)) return;
  state.currentStudentId = numId;
  try {
    await refreshScheduleTuition();
  } catch (err) {
    state.apiError = err.message;
  }
  notify();
}

export function getAuthUser() {
  return state.authUser;
}

export function getAuthToken() {
  return state.authToken;
}

export async function login(username, password) {
  const res = await fetchJson('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
  state.authToken = res.access_token;
  state.authUser = res.user;
  localStorage.setItem(AUTH_TOKEN_KEY, res.access_token);
  localStorage.setItem(AUTH_USER_KEY, JSON.stringify(res.user));
  await loadFromApi();
  return res.user;
}

export async function registerAccount(username, password, fullName) {
  return fetchJson('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify({ username, password, full_name: fullName, role: 'STUDENT' }),
  });
}

export function logout() {
  state.authToken = null;
  state.authUser = null;
  localStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(AUTH_USER_KEY);
  notify();
}

export function getApiState() {
  return state;
}

export function getStudents() {
  return state.students;
}

export function getCourses() {
  return state.courses;
}

export function getShifts() {
  return state.sections;
}

export function getCurrentStudent() {
  return state.students.find((s) => s.id === state.currentStudentId) || null;
}

export function getFaculty(maKhoa) {
  return maKhoa ? { maKhoa, tenKhoa: maKhoa } : null;
}

export function getStudentRegistrations() {
  return (state.scheduleSummary.items || []).map((item) => {
    const startP = Number(item.start_period || 1);
    const endP = Number(item.end_period || startP);
    return {
      enrollment_id: item.enrollment_id,
      tuition_amount: item.tuition_amount,
      course: {
        id: item.course_id,
        maMH: item.course_code,
        tenMH: item.course_name,
        loaiHocPhan: 'Chuyên ngành',
        soTinChi: item.credits,
        soTietLT: item.credits,
        soTietTH: 0,
        coThucHanh: false,
      },
      lecturer: {
        maGV: item.lecturer || 'GV',
        tenGV: item.lecturer || 'Chưa phân công',
      },
      shift: {
        id: item.section_id,
        maCa: item.section_code,
        tuanBatDau: 1,
        tuanKetThuc: SEMESTER_CONFIG.tongSoTuan,
        buoiHoc: [
          {
            loai: 'LT',
            thu: Number(item.day_of_week || 2),
            tietBatDau: startP,
            soTiet: Math.max(1, endP - startP + 1),
            maPhong: item.room || '---',
          },
        ],
      },
    };
  });
}

export function getStudentTotalCredits() {
  return Number(state.scheduleSummary.total_credits || 0);
}

export function getEstimatedTuition() {
  return Number(state.scheduleSummary.estimated_tuition || 0);
}

export function getStudentCourseRegistration(maMH) {
  return getStudentRegistrations().find((item) => item.course.maMH === maMH) || null;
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

export function evaluateShiftRegistration(maCa) {
  const shift = state.sections.find((s) => s.maCa === maCa);
  if (!shift) return { allowed: false, code: 'NOT_FOUND', reason: 'Không tìm thấy ca học.' };
  const existing = getStudentCourseRegistration(shift.maMH);
  if (existing && existing.shift.maCa === maCa) {
    return { allowed: false, code: 'ALREADY_THIS_SHIFT', reason: 'Bạn đã đăng ký ca học này.' };
  }
  if (existing && existing.shift.maCa !== maCa) {
    return {
      allowed: false,
      code: 'ALREADY_OTHER_SHIFT',
      reason: `Đã đăng ký ca ${existing.shift.maCa} cho môn này.`,
    };
  }
  if (shift.enrolledCount >= shift.siSoToiDa || shift.status === 'FULL') {
    return {
      allowed: false,
      code: 'FULL',
      reason: `Ca học đã đầy (${shift.enrolledCount}/${shift.siSoToiDa} SV).`,
    };
  }
  return { allowed: true, code: 'OK', reason: '' };
}

export async function registerShift(maCa) {
  const shift = state.sections.find((s) => s.maCa === maCa);
  const student = getCurrentStudent();
  if (!shift || !student) {
    return { ok: false, message: 'Chưa chọn sinh viên hoặc ca học.' };
  }
  try {
    await fetchJson('/api/enrollments', {
      method: 'POST',
      body: JSON.stringify({
        student_id: student.maSV,
        class_id: shift.maCa,
      }),
    });
    await loadFromApi();
    return { ok: true, message: `Đăng ký thành công ${shift.maMH} (${shift.maCa}).` };
  } catch (err) {
    return { ok: false, message: err.message || 'Đăng ký thất bại.' };
  }
}

export async function unregisterShift(maCa) {
  const shift = state.sections.find((s) => s.maCa === maCa);
  if (!shift || !state.currentStudentId) {
    return { ok: false, message: 'Chưa chọn sinh viên hoặc ca học.' };
  }
  try {
    const res = await fetchJson(
      `/api/enrollments/${shift.id}?student_id=${encodeURIComponent(state.currentStudentId)}`,
      { method: 'DELETE' }
    );
    await loadFromApi();
    return { ok: true, message: res.message || `Đã hủy đăng ký ${shift.maCa}.` };
  } catch (err) {
    return { ok: false, message: err.message || 'Hủy đăng ký thất bại.' };
  }
}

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
