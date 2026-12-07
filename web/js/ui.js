import {
  SEMESTER_CONFIG,
  FACULTIES,
  STUDENTS,
  COURSES,
  SHIFTS,
  PERIOD_SLOTS,
} from './data.js';
import {
  getCurrentStudent,
  getFaculty,
  getLecturer,
  getShiftEnrolledStudents,
  getStudentRegistrations,
  getStudentTotalCredits,
  getStudentCourseRegistration,
  evaluateShiftRegistration,
  registerShift,
  unregisterShift,
  getWeekDates,
  getDayLabel,
  getSessionName,
  formatPeriodsRange,
} from './store.js';

function esc(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function getCourseCategoryBadgeClass(loaiHocPhan) {
  if (loaiHocPhan === 'Đại cương') return 'badge-daicuong';
  if (loaiHocPhan === 'Chuyên ngành') return 'badge-chuyennganh';
  return 'badge-nghiepvu';
}

function formatCreditsAndPeriods(course) {
  const weeklyPeriods = course.soTietLT + course.soTietTH;
  if (course.coThucHanh) {
    return `${course.soTinChi} TC (${course.soTietLT} LT + ${course.soTietTH} TH = ${weeklyPeriods} tiết/tuần)`;
  }
  return `${course.soTinChi} TC (${course.soTietLT} LT = ${weeklyPeriods} tiết/tuần)`;
}

export function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4200);
}

export function renderHeaderControls(uiState) {
  const select = document.getElementById('student-select');
  const current = getCurrentStudent();

  if (select) {
    select.innerHTML = STUDENTS.map(
      (sv) =>
        `<option value="${esc(sv.maSV)}" ${sv.maSV === current.maSV ? 'selected' : ''}>${esc(sv.tenSV)} (${esc(sv.maSV)} - ${esc(sv.lop)})</option>`
    ).join('');
  }

  const creditStatus = document.getElementById('nav-credit-status');
  if (creditStatus) {
    const regs = getStudentRegistrations();
    const totalCredits = getStudentTotalCredits();
    const isNearMax = totalCredits >= SEMESTER_CONFIG.soTinChiToiDa;
    creditStatus.innerHTML = `
      <span class="status-pill">${esc(current.maSV)} &bull; Lớp ${esc(current.lop)}</span>
      <span class="status-pill ${isNearMax ? 'warn' : ''}">
        Đã ĐK: ${regs.length} môn &bull; ${totalCredits} / ${SEMESTER_CONFIG.soTinChiToiDa} tín chỉ
      </span>
    `;
  }

  document.querySelectorAll('.nav-tab').forEach((btn) => {
    const isActive = btn.dataset.tab === uiState.activeTab;
    btn.classList.toggle('active', isActive);
    btn.setAttribute('aria-selected', String(isActive));
  });

  document.querySelectorAll('.tab-panel').forEach((panel) => {
    panel.classList.toggle('active', panel.id === `tab-${uiState.activeTab}`);
  });
}

export function renderInfoTab(onSwitchTab) {
  const container = document.getElementById('tab-info');
  if (!container) return;

  const student = getCurrentStudent();
  const faculty = getFaculty(student.maKhoa);
  const totalCredits = getStudentTotalCredits();
  const regCount = getStudentRegistrations().length;

  container.innerHTML = `
    <div class="portal-panel">
      <div class="portal-panel-header center">Thông tin đăng ký học phần</div>
      <table class="info-kv-table">
        <tbody>
          <tr>
            <th>Thời gian đăng ký chính thức:</th>
            <td>${esc(SEMESTER_CONFIG.thoiGianDangKy)}</td>
          </tr>
          <tr>
            <th>Thời gian đóng học phí:</th>
            <td>${esc(SEMESTER_CONFIG.thoiGianDongHocPhi)}</td>
          </tr>
          <tr>
            <th>Nơi đóng học phí:</th>
            <td>${esc(SEMESTER_CONFIG.noiDongHocPhi)}</td>
          </tr>
          <tr>
            <th>Số tín chỉ đăng ký tối đa:</th>
            <td>${SEMESTER_CONFIG.soTinChiToiDa}</td>
          </tr>
          <tr>
            <th>Cho phép trùng thời khóa biểu:</th>
            <td>${SEMESTER_CONFIG.choPhepTrungTKB ? 'Được phép' : 'Không được phép'}</td>
          </tr>
          <tr>
            <th>Kiểm tra tiên quyết:</th>
            <td>${SEMESTER_CONFIG.kiemTraTienQuyet ? 'Có kiểm tra' : 'Không kiểm tra'}</td>
          </tr>
          <tr>
            <th>Hiển thị học phí:</th>
            <td>${SEMESTER_CONFIG.hienThiHocPhi ? 'Hiển thị' : 'Không hiển thị'}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="info-grid">
      <div class="portal-panel">
        <div class="portal-panel-header">
          <span>Thông tin sinh viên hiện tại</span>
          <button type="button" class="btn btn-sm btn-outline" data-action="goto-register">Đăng ký học phần &rarr;</button>
        </div>
        <div class="portal-panel-body">
          <div class="student-card-grid">
            <div class="mini-stat">
              <div class="mini-stat-label">Mã sinh viên</div>
              <div class="mini-stat-value">${esc(student.maSV)}</div>
            </div>
            <div class="mini-stat">
              <div class="mini-stat-label">Họ và tên</div>
              <div class="mini-stat-value">${esc(student.tenSV)}</div>
            </div>
            <div class="mini-stat">
              <div class="mini-stat-label">Lớp sinh hoạt</div>
              <div class="mini-stat-value">${esc(student.lop)}</div>
            </div>
            <div class="mini-stat">
              <div class="mini-stat-label">Khoa quản lý</div>
              <div class="mini-stat-value">${esc(faculty?.tenKhoa || student.maKhoa)} (${esc(student.maKhoa)})</div>
            </div>
            <div class="mini-stat">
              <div class="mini-stat-label">Học phần đã đăng ký</div>
              <div class="mini-stat-value">${regCount} học phần</div>
            </div>
            <div class="mini-stat">
              <div class="mini-stat-label">Tín chỉ tích lũy HK1</div>
              <div class="mini-stat-value">${totalCredits} / ${SEMESTER_CONFIG.soTinChiToiDa} TC</div>
            </div>
          </div>
        </div>
      </div>

      <div class="portal-panel">
        <div class="portal-panel-header">
          <span>Quy định &amp; Quy tắc đăng ký ca học</span>
          <button type="button" class="btn btn-sm btn-outline" data-action="goto-timetable">Xem Thời khóa biểu &rarr;</button>
        </div>
        <div class="portal-panel-body">
          <ul style="margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 6px; font-size: 13.5px;">
            <li>Mỗi môn học có <strong>nhiều giảng viên</strong> giảng dạy và <strong>nhiều ca học</strong> theo lịch dạy của giảng viên; có thể gồm <strong>Lý thuyết + Thực hành</strong> hoặc <strong>chỉ Lý thuyết</strong> với mã phòng học riêng cho từng buổi.</li>
            <li>Mỗi sinh viên chỉ được đăng ký <strong>duy nhất 1 giảng viên và 1 ca học</strong> cho mỗi môn học.</li>
            <li>Số <strong>tín chỉ</strong> quy định trực tiếp số tiết phải học mỗi tuần; mỗi ca học có <strong>giới hạn sĩ số tối đa</strong> (nếu ca đã đầy phải chọn ca khác).</li>
            <li>Thời khóa biểu chia rõ 3 buổi: <strong>Buổi sáng (Tiết 1–5)</strong>, <strong>Buổi chiều (Tiết 6–9)</strong> và <strong>Buổi tối (Tiết 10–12)</strong> kèm ngày tháng và tuần học.</li>
          </ul>
        </div>
      </div>
    </div>
  `;

  container.querySelector('[data-action="goto-register"]')?.addEventListener('click', () => {
    onSwitchTab('register');
  });
  container.querySelector('[data-action="goto-timetable"]')?.addEventListener('click', () => {
    onSwitchTab('timetable');
  });
}

function getFilteredCourses(filters) {
  const q = filters.search.trim().toLowerCase();
  return COURSES.filter((course) => {
    if (filters.faculty !== 'ALL' && course.maKhoa !== filters.faculty) return false;
    if (filters.category !== 'ALL' && course.loaiHocPhan !== filters.category) return false;
    if (filters.mode === 'LT_ONLY' && course.coThucHanh) return false;
    if (filters.mode === 'LT_TH' && !course.coThucHanh) return false;

    if (q) {
      const courseShifts = SHIFTS.filter((s) => s.maMH === course.maMH);
      const lecturerMatches = courseShifts.some((s) => {
        const gv = getLecturer(s.maGV);
        return gv && (gv.tenGV.toLowerCase().includes(q) || gv.maGV.toLowerCase().includes(q));
      });
      const hitCourse =
        course.maMH.toLowerCase().includes(q) || course.tenMH.toLowerCase().includes(q);
      if (!hitCourse && !lecturerMatches) return false;
    }
    return true;
  });
}

export function renderRegisterTab(uiState, onStateChange, onSwitchTab) {
  const container = document.getElementById('tab-register');
  if (!container) return;

  const filteredCourses = getFilteredCourses(uiState.filters);
  if (
    filteredCourses.length > 0 &&
    !filteredCourses.some((c) => c.maMH === uiState.selectedCourseId)
  ) {
    uiState.selectedCourseId = filteredCourses[0].maMH;
  }

  const selectedCourse =
    filteredCourses.find((c) => c.maMH === uiState.selectedCourseId) || null;
  const studentRegs = getStudentRegistrations();
  const totalCredits = getStudentTotalCredits();

  container.innerHTML = `
    <div class="portal-panel">
      <div class="portal-panel-header">
        <span>Đăng ký học phần &amp; Chọn giảng viên / ca học</span>
        <span>Tổng tín chỉ: ${totalCredits} / ${SEMESTER_CONFIG.soTinChiToiDa} TC</span>
      </div>

      <div class="filter-bar">
        <div class="filter-field search">
          <label for="filter-search">Tìm kiếm (Mã môn, Tên môn, Giảng viên)</label>
          <input id="filter-search" class="form-control" type="text" placeholder="Ví dụ: INT1310, Web, Nguyễn Văn An..." value="${esc(uiState.filters.search)}" />
        </div>
        <div class="filter-field">
          <label for="filter-faculty">Khoa</label>
          <select id="filter-faculty" class="form-control">
            <option value="ALL">Tất cả các khoa</option>
            ${FACULTIES.map(
              (f) =>
                `<option value="${esc(f.maKhoa)}" ${uiState.filters.faculty === f.maKhoa ? 'selected' : ''}>${esc(f.maKhoa)} - ${esc(f.tenKhoa)}</option>`
            ).join('')}
          </select>
        </div>
        <div class="filter-field">
          <label for="filter-category">Nhóm học phần</label>
          <select id="filter-category" class="form-control">
            <option value="ALL" ${uiState.filters.category === 'ALL' ? 'selected' : ''}>Tất cả nhóm</option>
            <option value="Đại cương" ${uiState.filters.category === 'Đại cương' ? 'selected' : ''}>Đại cương</option>
            <option value="Chuyên ngành" ${uiState.filters.category === 'Chuyên ngành' ? 'selected' : ''}>Chuyên ngành</option>
            <option value="Nghiệp vụ" ${uiState.filters.category === 'Nghiệp vụ' ? 'selected' : ''}>Nghiệp vụ</option>
          </select>
        </div>
        <div class="filter-field">
          <label for="filter-mode">Hình thức học</label>
          <select id="filter-mode" class="form-control">
            <option value="ALL" ${uiState.filters.mode === 'ALL' ? 'selected' : ''}>Tất cả hình thức</option>
            <option value="LT_ONLY" ${uiState.filters.mode === 'LT_ONLY' ? 'selected' : ''}>Chỉ Lý thuyết</option>
            <option value="LT_TH" ${uiState.filters.mode === 'LT_TH' ? 'selected' : ''}>Lý thuyết + Thực hành</option>
          </select>
        </div>
      </div>

      <div class="portal-panel-body">
        <div class="reg-workspace">
          <!-- Danh sách học phần -->
          <div class="portal-panel" style="margin-bottom: 0;">
            <div class="portal-panel-header" style="background: #335c85; font-size: 13px;">
              <span>Danh sách học phần (${filteredCourses.length})</span>
            </div>
            <div class="course-list">
              ${
                filteredCourses.length === 0
                  ? `<div class="empty-state">Không có học phần nào khớp bộ lọc.</div>`
                  : filteredCourses
                      .map((course) => {
                        const reg = getStudentCourseRegistration(course.maMH);
                        const shifts = SHIFTS.filter((s) => s.maMH === course.maMH);
                        const openCount = shifts.filter(
                          (s) => getShiftEnrolledStudents(s.maCa).length < s.siSoToiDa
                        ).length;
                        const faculty = getFaculty(course.maKhoa);
                        return `
                          <button type="button" class="course-item ${selectedCourse?.maMH === course.maMH ? 'active' : ''}" data-course-id="${esc(course.maMH)}">
                            <div class="course-item-top">
                              <span class="course-code">${esc(course.maMH)}</span>
                              <div style="display:flex; gap:4px; align-items:center;">
                                ${reg ? `<span class="badge badge-success">Đã ĐK (${esc(reg.shift.maCa)})</span>` : ''}
                                <span class="badge ${getCourseCategoryBadgeClass(course.loaiHocPhan)}">${esc(course.loaiHocPhan)}</span>
                              </div>
                            </div>
                            <div class="course-title">${esc(course.tenMH)}</div>
                            <div class="course-meta">
                              <span>${course.soTinChi} TC (${course.soTietLT + course.soTietTH} tiết/tuần)</span>
                              <span>&bull;</span>
                              <span>${esc(faculty?.maKhoa || course.maKhoa)}</span>
                              <span>&bull;</span>
                              <span>${openCount}/${shifts.length} ca còn chỗ</span>
                            </div>
                          </button>
                        `;
                      })
                      .join('')
              }
            </div>
          </div>

          <!-- Chi tiết môn & ca học theo giảng viên -->
          <div>
            ${renderCourseShiftsDetail(selectedCourse, uiState)}
          </div>
        </div>
      </div>
    </div>

    <!-- Danh sách đã đăng ký -->
    <div class="portal-panel">
      <div class="portal-panel-header">
        <span>Học phần đã đăng ký trong học kỳ (${studentRegs.length} môn &bull; ${totalCredits}/${SEMESTER_CONFIG.soTinChiToiDa} tín chỉ)</span>
        <button type="button" class="btn btn-sm btn-outline" id="btn-view-tt-from-reg">Xem Thời khóa biểu &rarr;</button>
      </div>
      <div class="data-table-wrap">
        ${
          studentRegs.length === 0
            ? `<div class="empty-state">Sinh viên chưa đăng ký học phần nào. Hãy chọn môn học ở phía trên để đăng ký.</div>`
            : `
              <table class="data-table">
                <thead>
                  <tr>
                    <th>STT</th>
                    <th>Mã MH</th>
                    <th>Tên học phần</th>
                    <th>Nhóm HP</th>
                    <th>Tín chỉ / Số tiết</th>
                    <th>Mã ca</th>
                    <th>Giảng viên</th>
                    <th>Lịch học &amp; Mã phòng</th>
                    <th>Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  ${studentRegs
                    .map((item, idx) => {
                      const scheduleHtml = item.shift.buoiHoc
                        .map(
                          (b) => `
                            <div>
                              <span class="badge ${b.loai === 'LT' ? 'badge-lt' : 'badge-th'}">${b.loai}</span>
                              ${esc(getDayLabel(b.thu))}, ${esc(formatPeriodsRange(b.tietBatDau, b.soTiet))}
                              (${esc(getSessionName(b.tietBatDau))})
                              &mdash; Phòng <span class="room-chip">${esc(b.maPhong)}</span>
                            </div>
                          `
                        )
                        .join('');
                      return `
                        <tr>
                          <td>${idx + 1}</td>
                          <td><strong>${esc(item.course.maMH)}</strong></td>
                          <td>${esc(item.course.tenMH)}</td>
                          <td><span class="badge ${getCourseCategoryBadgeClass(item.course.loaiHocPhan)}">${esc(item.course.loaiHocPhan)}</span></td>
                          <td>${esc(formatCreditsAndPeriods(item.course))}</td>
                          <td><code>${esc(item.shift.maCa)}</code></td>
                          <td>${esc(item.lecturer.tenGV)}<br><small style="color:#64748b;">${esc(item.lecturer.maGV)}</small></td>
                          <td>${scheduleHtml}</td>
                          <td>
                            <button type="button" class="btn btn-sm btn-danger-outline" data-unregister-ca="${esc(item.shift.maCa)}">Hủy ĐK</button>
                          </td>
                        </tr>
                      `;
                    })
                    .join('')}
                </tbody>
              </table>
            `
        }
      </div>
    </div>
  `;

  // Gắn sự kiện lọc & chọn môn
  const searchInput = container.querySelector('#filter-search');
  searchInput?.addEventListener('input', (e) => {
    uiState.filters.search = e.target.value;
    const caret = e.target.selectionStart;
    onStateChange();
    const nextSearch = document.getElementById('filter-search');
    if (nextSearch) {
      nextSearch.focus();
      nextSearch.setSelectionRange(caret, caret);
    }
  });

  container.querySelector('#filter-faculty')?.addEventListener('change', (e) => {
    uiState.filters.faculty = e.target.value;
    onStateChange();
  });

  container.querySelector('#filter-category')?.addEventListener('change', (e) => {
    uiState.filters.category = e.target.value;
    onStateChange();
  });

  container.querySelector('#filter-mode')?.addEventListener('change', (e) => {
    uiState.filters.mode = e.target.value;
    onStateChange();
  });

  container.querySelectorAll('[data-course-id]').forEach((btn) => {
    btn.addEventListener('click', () => {
      uiState.selectedCourseId = btn.dataset.courseId;
      onStateChange();
    });
  });

  container.querySelectorAll('[data-register-ca]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const res = registerShift(btn.dataset.registerCa);
      showToast(res.message, res.ok ? 'success' : 'error');
    });
  });

  container.querySelectorAll('[data-unregister-ca]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const res = unregisterShift(btn.dataset.unregisterCa);
      showToast(res.message, res.ok ? 'success' : 'error');
    });
  });

  container.querySelectorAll('[data-toggle-enrolled]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const maCa = btn.dataset.toggleEnrolled;
      if (uiState.expandedShiftIds.has(maCa)) {
        uiState.expandedShiftIds.delete(maCa);
      } else {
        uiState.expandedShiftIds.add(maCa);
      }
      onStateChange();
    });
  });

  container.querySelector('#btn-view-tt-from-reg')?.addEventListener('click', () => {
    onSwitchTab('timetable');
  });
}

function renderCourseShiftsDetail(course, uiState) {
  if (!course) {
    return `<div class="empty-state">Vui lòng chọn một học phần ở cột bên trái để xem danh sách giảng viên và ca học.</div>`;
  }

  const faculty = getFaculty(course.maKhoa);
  const shifts = SHIFTS.filter((s) => s.maMH === course.maMH);
  const existingReg = getStudentCourseRegistration(course.maMH);

  // Gom nhóm ca học theo giảng viên
  const groupedByLecturer = new Map();
  for (const shift of shifts) {
    if (!groupedByLecturer.has(shift.maGV)) {
      groupedByLecturer.set(shift.maGV, []);
    }
    groupedByLecturer.get(shift.maGV).push(shift);
  }

  const totalSemesterPeriods = course.soTinChi * 15;

  return `
    <div class="course-detail-header">
      <div>
        <h3 class="course-detail-title">${esc(course.maMH)} &mdash; ${esc(course.tenMH)}</h3>
        <div style="display:flex; flex-wrap:wrap; gap:8px; align-items:center; font-size:12.5px; color:#475569;">
          <span class="badge ${getCourseCategoryBadgeClass(course.loaiHocPhan)}">Học phần ${esc(course.loaiHocPhan)}</span>
          <span>Khoa: <strong>${esc(faculty?.tenKhoa || course.maKhoa)} (${esc(course.maKhoa)})</strong></span>
          <span>&bull;</span>
          <span>Số tiết theo tín chỉ: <strong>${esc(formatCreditsAndPeriods(course))}</strong> (${totalSemesterPeriods} tiết/học kỳ)</span>
          <span>&bull;</span>
          <span>Hình thức: <strong>${course.coThucHanh ? 'Lý thuyết + Thực hành' : 'Chỉ có Lý thuyết'}</strong></span>
        </div>
      </div>
      ${
        existingReg
          ? `<span class="badge badge-success" style="font-size:12.5px; padding:5px 10px;">Đang đăng ký: ${esc(existingReg.shift.maCa)} (${esc(existingReg.lecturer.tenGV)})</span>`
          : ''
      }
    </div>

    <div class="rule-banner">
      <strong>Lưu ý đăng ký:</strong> 1 môn học có nhiều giảng viên và nhiều ca học khác nhau (mỗi buổi có mã phòng riêng). Sinh viên chỉ được đăng ký <strong>duy nhất 1 giảng viên và 1 ca học</strong> cho môn này; nếu ca học đã đầy sĩ số, vui lòng chọn ca học khác.
    </div>

    ${Array.from(groupedByLecturer.entries())
      .map(([maGV, gvShifts]) => {
        const gv = getLecturer(maGV);
        const gvFaculty = gv ? getFaculty(gv.maKhoa) : null;
        return `
          <div class="lecturer-group">
            <div class="lecturer-group-head">
              <div>
                <strong>Giảng viên: ${esc(gv?.tenGV || maGV)}</strong>
                <span style="color:#64748b; font-size:12.5px; margin-left:6px;">
                  (Mã GV: <code>${esc(maGV)}</code> &bull; ${esc(gvFaculty?.tenKhoa || '')})
                </span>
              </div>
              <span class="badge badge-neutral">${gvShifts.length} ca giảng dạy</span>
            </div>
            <div>
              ${gvShifts
                .map((shift) => renderShiftRow(shift, uiState))
                .join('')}
            </div>
          </div>
        `;
      })
      .join('')}
  `;
}

function renderShiftRow(shift, uiState) {
  const enrolledStudents = getShiftEnrolledStudents(shift.maCa);
  const enrolledCount = enrolledStudents.length;
  const isFull = enrolledCount >= shift.siSoToiDa;
  const pct = Math.min(100, Math.round((enrolledCount / shift.siSoToiDa) * 100));
  const evalResult = evaluateShiftRegistration(shift.maCa);
  const isRegisteredThis = evalResult.code === 'ALREADY_THIS_SHIFT';
  const isExpanded = uiState.expandedShiftIds.has(shift.maCa);

  let rowClass = 'shift-row';
  if (isRegisteredThis) rowClass += ' is-registered';
  else if (isFull) rowClass += ' is-full';

  return `
    <div class="${rowClass}">
      <div>
        <div class="shift-head-line">
          <strong>Ca học: <code>${esc(shift.maCa)}</code></strong>
          <span class="badge badge-neutral">Tuần ${shift.tuanBatDau} &ndash; ${shift.tuanKetThuc}</span>
          ${
            isRegisteredThis
              ? `<span class="badge badge-success">Ca bạn đã đăng ký</span>`
              : isFull
                ? `<span class="badge badge-danger">Đã đầy (${enrolledCount}/${shift.siSoToiDa})</span>`
                : `<span class="badge badge-lt">Còn ${shift.siSoToiDa - enrolledCount} chỗ</span>`
          }
        </div>

        <div class="shift-sessions">
          ${shift.buoiHoc
            .map(
              (b) => `
                <div class="session-line">
                  <span class="badge ${b.loai === 'LT' ? 'badge-lt' : 'badge-th'}">
                    ${b.loai === 'LT' ? 'Lý thuyết' : 'Thực hành'}
                  </span>
                  <strong>${esc(getDayLabel(b.thu))}</strong>
                  <span>&bull; ${esc(formatPeriodsRange(b.tietBatDau, b.soTiet))} (${b.soTiet} tiết &ndash; ${esc(getSessionName(b.tietBatDau))})</span>
                  <span>&bull; Phòng: <span class="room-chip">${esc(b.maPhong)}</span></span>
                </div>
              `
            )
            .join('')}
        </div>

        <div class="capacity-wrap">
          <span>Sĩ số: <strong>${enrolledCount}/${shift.siSoToiDa}</strong> SV</span>
          <div class="capacity-bar" aria-label="Sĩ số ${enrolledCount}/${shift.siSoToiDa}">
            <div class="capacity-fill ${isFull ? 'full' : ''}" style="width: ${pct}%;"></div>
          </div>
          <button type="button" class="enrolled-toggle" data-toggle-enrolled="${esc(shift.maCa)}">
            ${isExpanded ? 'Ẩn danh sách SV' : `Xem ${enrolledCount} SV đã ĐK`}
          </button>
        </div>

        ${
          isExpanded
            ? `
              <div class="enrolled-list">
                <strong>Sinh viên đang theo học ca ${esc(shift.maCa)}:</strong>
                ${
                  enrolledStudents.length === 0
                    ? `<div style="margin-top:4px; color:#64748b;">Chưa có sinh viên nào đăng ký ca này.</div>`
                    : `<ul>
                        ${enrolledStudents
                          .map((s) => `<li><code>${esc(s.maSV)}</code> &ndash; ${esc(s.tenSV)} (Lớp ${esc(s.lop)})</li>`)
                          .join('')}
                      </ul>`
                }
              </div>
            `
            : ''
        }
      </div>

      <div class="shift-actions">
        ${
          isRegisteredThis
            ? `<button type="button" class="btn btn-danger-outline" data-unregister-ca="${esc(shift.maCa)}">Hủy đăng ký</button>`
            : `<button type="button" class="btn btn-primary" data-register-ca="${esc(shift.maCa)}" ${evalResult.allowed ? '' : 'disabled'}>
                ${isFull ? 'Hết chỗ (Chọn ca khác)' : 'Đăng ký ca này'}
              </button>`
        }
        ${
          !isRegisteredThis && !evalResult.allowed
            ? `<div class="shift-reason">${esc(evalResult.reason)}</div>`
            : ''
        }
      </div>
    </div>
  `;
}

export function renderTimetableTab(uiState, onStateChange) {
  const container = document.getElementById('tab-timetable');
  if (!container) return;

  const weekNum = uiState.selectedWeek;
  const weekDays = getWeekDates(weekNum);
  const student = getCurrentStudent();
  const studentRegs = getStudentRegistrations();
  const totalCredits = getStudentTotalCredits();

  // Map lịch học trong tuần đang chọn
  // key: `${thu}-${tiet}` -> { start: true, span, reg, session } hoặc 'OCCUPIED'
  const cellMap = new Map();
  let morningCount = 0;
  let afternoonCount = 0;
  let eveningCount = 0;

  for (const reg of studentRegs) {
    if (weekNum < reg.shift.tuanBatDau || weekNum > reg.shift.tuanKetThuc) continue;
    for (const session of reg.shift.buoiHoc) {
      if (session.tietBatDau <= 5) morningCount += session.soTiet;
      else if (session.tietBatDau <= 9) afternoonCount += session.soTiet;
      else eveningCount += session.soTiet;

      cellMap.set(`${session.thu}-${session.tietBatDau}`, {
        start: true,
        span: session.soTiet,
        reg,
        session,
      });
      for (let t = session.tietBatDau + 1; t < session.tietBatDau + session.soTiet; t++) {
        cellMap.set(`${session.thu}-${t}`, 'OCCUPIED');
      }
    }
  }

  const weekOptions = Array.from({ length: SEMESTER_CONFIG.tongSoTuan }, (_, i) => {
    const w = i + 1;
    const days = getWeekDates(w);
    return `<option value="${w}" ${w === weekNum ? 'selected' : ''}>Tuần ${w} (${days[0].formatted} - ${days[6].formatted})</option>`;
  }).join('');

  const buildSessionRows = (sessionKey, sessionLabel, startTiet, endTiet) => {
    const slots = PERIOD_SLOTS.filter((p) => p.tiet >= startTiet && p.tiet <= endTiet);
    return slots
      .map((slot, idx) => {
        const dayCells = weekDays
          .map((d) => {
            const entry = cellMap.get(`${d.thu}-${slot.tiet}`);
            if (entry === 'OCCUPIED') return '';
            if (!entry) return `<td class="tt-cell-empty"></td>`;

            const { span, reg, session } = entry;
            const isTH = session.loai === 'TH';
            return `
              <td class="tt-cell-filled" rowspan="${span}">
                <div class="tt-block ${isTH ? 'type-th' : 'type-lt'}" style="min-height: ${span * 54 - 8}px;">
                  <div>
                    <div style="display:flex; justify-content:space-between; gap:4px; align-items:center; margin-bottom:2px;">
                      <span class="tt-block-code">${esc(reg.course.maMH)}</span>
                      <span class="badge ${isTH ? 'badge-th' : 'badge-lt'}">${isTH ? 'Thực hành' : 'Lý thuyết'}</span>
                    </div>
                    <div class="tt-block-title">${esc(reg.course.tenMH)}</div>
                  </div>
                  <div class="tt-block-meta">
                    <div>Phòng: <strong>${esc(session.maPhong)}</strong></div>
                    <div>GV: ${esc(reg.lecturer.tenGV)} (${esc(reg.lecturer.maGV)})</div>
                  </div>
                  <div class="tt-block-footer">
                    <span>${esc(formatPeriodsRange(session.tietBatDau, session.soTiet))}</span>
                    <span>${reg.course.soTinChi} TC &bull; ${esc(reg.shift.maCa)}</span>
                  </div>
                </div>
              </td>
            `;
          })
          .join('');

        const rowClass = idx === 0 && sessionKey !== 'sang' ? ' class="session-divider-top"' : '';
        return `
          <tr${rowClass}>
            ${
              idx === 0
                ? `<td class="session-vertical-cell session-${sessionKey}" rowspan="${slots.length}">${esc(sessionLabel)}</td>`
                : ''
            }
            <td class="period-label-cell">
              <div class="period-num">${esc(slot.label)}</div>
              <div class="period-time">${esc(slot.time)}</div>
            </td>
            ${dayCells}
          </tr>
        `;
      })
      .join('');
  };

  container.innerHTML = `
    <div class="portal-panel">
      <div class="portal-panel-header">
        <span>Thời khóa biểu tuần &mdash; SV: ${esc(student.tenSV)} (${esc(student.maSV)} - Lớp ${esc(student.lop)})</span>
        <span>${studentRegs.length} học phần &bull; ${totalCredits}/${SEMESTER_CONFIG.soTinChiToiDa} tín chỉ</span>
      </div>

      <div class="timetable-toolbar">
        <div class="week-controls">
          <button type="button" class="btn btn-sm btn-outline" id="btn-prev-week" ${weekNum <= 1 ? 'disabled' : ''}>&larr; Tuần trước</button>
          <select id="select-week" class="form-control" style="min-width: 250px;">
            ${weekOptions}
          </select>
          <button type="button" class="btn btn-sm btn-outline" id="btn-next-week" ${weekNum >= SEMESTER_CONFIG.tongSoTuan ? 'disabled' : ''}>Tuần sau &rarr;</button>
          <button type="button" class="btn btn-sm btn-primary" id="btn-print-tt">In thời khóa biểu</button>
        </div>

        <div class="timetable-legend">
          <span class="badge badge-lt">Lý thuyết</span>
          <span class="badge badge-th">Thực hành</span>
          <span>Sáng (T1–5): <strong>${morningCount} tiết</strong></span>
          <span>&bull; Chiều (T6–9): <strong>${afternoonCount} tiết</strong></span>
          <span>&bull; Tối (T10–12): <strong>${eveningCount} tiết</strong></span>
        </div>
      </div>

      <div class="timetable-scroll">
        <table class="timetable-table">
          <thead>
            <tr>
              <th class="col-session">Buổi</th>
              <th class="col-period">Tiết học</th>
              ${weekDays
                .map(
                  (d) => `
                    <th>
                      <span class="th-day-name">${esc(d.label)}</span>
                      <span class="th-day-date">${esc(d.formatted)}</span>
                    </th>
                  `
                )
                .join('')}
            </tr>
          </thead>
          <tbody>
            <!-- BUỔI SÁNG: Tiết 1 - 5 -->
            ${buildSessionRows('sang', 'Buổi sáng', 1, 5)}

            <!-- BUỔI CHIỀU: Tiết 6 - 9 (gạch ngang đậm phân cách) -->
            ${buildSessionRows('chieu', 'Buổi chiều', 6, 9)}

            <!-- BUỔI TỐI: Tiết 10 - 12 (gạch ngang đậm phân cách) -->
            ${buildSessionRows('toi', 'Buổi tối', 10, 12)}
          </tbody>
        </table>
      </div>
    </div>
  `;

  container.querySelector('#select-week')?.addEventListener('change', (e) => {
    uiState.selectedWeek = Number(e.target.value);
    onStateChange();
  });

  container.querySelector('#btn-prev-week')?.addEventListener('click', () => {
    if (uiState.selectedWeek > 1) {
      uiState.selectedWeek -= 1;
      onStateChange();
    }
  });

  container.querySelector('#btn-next-week')?.addEventListener('click', () => {
    if (uiState.selectedWeek < SEMESTER_CONFIG.tongSoTuan) {
      uiState.selectedWeek += 1;
      onStateChange();
    }
  });

  container.querySelector('#btn-print-tt')?.addEventListener('click', () => {
    window.print();
  });
}
