// Tab "Báo cáo lớp học phần" (US8): xem fill_rate, bảng sinh viên (có Email), tải CSV/XLSX.
// Chỉ ADMIN / ACADEMIC_AFFAIR dùng được; mọi request gửi kèm Bearer token.
import { esc, dataTable, loadingState, emptyState, errorState, exportButton } from './components.js';

const REPORT_ROLES = ['ADMIN', 'ACADEMIC_AFFAIR'];
const COLUMNS = [
  { label: 'STT', render: (r) => r.index },
  { label: 'Mã SV', render: (r) => r.student_id },
  { label: 'Họ tên', render: (r) => r.full_name },
  { label: 'Lớp sinh hoạt', render: (r) => r.class_group },
  { label: 'Email', render: (r) => r.email },
  { label: 'Ngày giờ đăng ký', render: (r) => formatDateTime(r.registered_at) },
];

const state = {
  classId: '',
  sections: [],
  report: null,
  status: 'idle', // idle | loading | ready | error | denied
  message: '',
  requestSeq: 0, // chỉ kết quả của yêu cầu MỚI NHẤT được hiển thị
};

export function getToken() {
  try {
    return localStorage.getItem('access_token') || localStorage.getItem('token') || '';
  } catch (_) {
    return '';
  }
}

export function getRole() {
  try {
    const user = JSON.parse(localStorage.getItem('user') || '{}');
    return String(user.role || localStorage.getItem('role') || '').toUpperCase();
  } catch (_) {
    return '';
  }
}

export function canViewReport() {
  return REPORT_ROLES.includes(getRole());
}

function authHeaders() {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function formatDateTime(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso || '';
  const p = (n) => String(n).padStart(2, '0');
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function panel() {
  return document.getElementById('tab-report');
}

function failureMessage(status) {
  if (status === 401) return 'Phiên đăng nhập hết hạn hoặc chưa đăng nhập. Vui lòng đăng nhập lại.';
  if (status === 403) return 'Bạn không có quyền xem báo cáo này (chỉ ADMIN / ACADEMIC_AFFAIR).';
  if (status === 404) return 'Không tìm thấy lớp học phần.';
  return `Không tải được báo cáo (mã lỗi ${status}).`;
}

async function loadSections() {
  const res = await fetch('/api/sections', { headers: authHeaders() });
  if (!res.ok) throw new Error(failureMessage(res.status));
  const payload = await res.json();
  const list = Array.isArray(payload) ? payload : payload.items || [];
  state.sections = list.map((s) => ({
    code: s.section_code,
    label: `${s.section_code}${s.course_name ? ' – ' + s.course_name : ''}`,
  }));
}

export async function loadReport(classId = state.classId) {
  state.classId = classId;
  const seq = ++state.requestSeq;
  state.report = null;
  if (!classId) {
    state.status = 'idle';
    render();
    return;
  }
  state.status = 'loading';
  render();
  try {
    const res = await fetch(
      `/api/classes/${encodeURIComponent(classId)}/enrollments/report`,
      { headers: authHeaders(), cache: 'no-store' }
    );
    if (seq !== state.requestSeq) return; // phản hồi cũ về sau khi đã chuyển lớp
    if (!res.ok) {
      if (res.status === 401) {
        clearSession();
        root_login_notice();
        return;
      }
      state.status = res.status === 403 ? 'denied' : 'error';
      state.message = failureMessage(res.status);
      render();
      return;
    }
    const data = await res.json();
    if (seq !== state.requestSeq || data.class_id !== classId) return;
    state.report = data;
    state.status = 'ready';
  } catch (_) {
    if (seq !== state.requestSeq) return;
    state.status = 'error';
    state.message = 'Lỗi kết nối. Vui lòng thử lại.';
  }
  render();
}

async function download(format) {
  const classId = state.classId;
  if (!classId) return;
  try {
    const res = await fetch(
      `/api/classes/${encodeURIComponent(classId)}/enrollments/export?format=${format}`,
      { headers: authHeaders(), cache: 'no-store' }
    );
    if (!res.ok) {
      setNotice(failureMessage(res.status));
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `lop_${classId.replace(/[^A-Za-z0-9_-]/g, '_')}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setNotice('');
  } catch (_) {
    setNotice('Lỗi kết nối khi tải tệp.');
  }
}

function setNotice(text) {
  const el = document.getElementById('report-notice');
  if (el) el.innerHTML = text ? errorState(text) : '';
}

function resultHtml() {
  switch (state.status) {
    case 'loading':
      return loadingState('Đang tải báo cáo…');
    case 'denied':
    case 'error':
      return errorState(state.message, 'retry');
    case 'ready': {
      const r = state.report;
      if (!r.students.length) return summaryHtml(r) + emptyState('Lớp chưa có sinh viên đăng ký.');
      return summaryHtml(r) + dataTable(COLUMNS.map((c) => ({ label: c.label, render: c.render })), r.students, {
        caption: `Danh sách sinh viên lớp ${r.class_id}`,
      });
    }
    default:
      return emptyState('Chọn một lớp học phần để xem báo cáo.');
  }
}

function summaryHtml(r) {
  const pct = Math.round((r.fill_rate || 0) * 1000) / 10;
  return `<div class="report-summary">
    <div><strong>${esc(r.course_code)} – ${esc(r.course_name)}</strong> (${esc(r.class_id)})
      · GV: ${esc(r.lecturer || '—')}${r.semester ? ' · ' + esc(r.semester) : ''}</div>
    <div class="report-fill" data-testid="fill-rate">Sĩ số: <strong>${r.total}/${r.capacity}</strong>
      · Tỷ lệ lấp đầy: <strong>${pct}%</strong></div>
    <div class="fill-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}">
      <span style="width:${Math.min(100, pct)}%"></span></div>
  </div>`;
}

function loginHtml(message = '') {
  return `<div class="portal-panel report-panel">
    <h2>Báo cáo lớp học phần</h2>
    <p>Đăng nhập bằng tài khoản ADMIN / ACADEMIC_AFFAIR để xem báo cáo.</p>
    <form id="report-login" class="report-toolbar" autocomplete="on">
      <label for="report-user">Tên đăng nhập</label>
      <input id="report-user" name="username" required autocomplete="username" />
      <label for="report-pass">Mật khẩu</label>
      <input id="report-pass" name="password" type="password" required autocomplete="current-password" />
      <button type="submit" class="ui-btn">Đăng nhập</button>
    </form>
    <div id="report-login-msg">${message ? errorState(message) : ''}</div>
  </div>`;
}

function clearSession() {
  try {
    ['access_token', 'token', 'user', 'role'].forEach((k) => localStorage.removeItem(k));
  } catch (_) {}
  state.sections = [];
  state.classId = '';
  state.report = null;
  state.status = 'idle';
}

async function login(username, password) {
  const res = await fetch('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) {
    return res.status === 401
      ? 'Tên đăng nhập hoặc mật khẩu không đúng.'
      : `Đăng nhập thất bại (mã lỗi ${res.status}).`;
  }
  const data = await res.json();
  try {
    localStorage.setItem('access_token', data.access_token);
    localStorage.setItem('user', JSON.stringify(data.user || {}));
  } catch (_) {}
  window.dispatchEvent(new Event('crms-session-changed'));
  await openReportTab();
  return '';
}

function render() {
  const root = panel();
  if (!root) return;
  if (!getToken()) {
    root.innerHTML = loginHtml();
    return;
  }
  if (!canViewReport()) {
    root.innerHTML = `<div class="portal-panel report-panel">${errorState(
      'Chỉ ADMIN / ACADEMIC_AFFAIR mới được xem báo cáo lớp học phần.'
    )}<button type="button" class="ui-btn" data-action="logout">Đăng nhập tài khoản khác</button></div>`;
    return;
  }
  const options = state.sections
    .map((s) => `<option value="${esc(s.code)}"${s.code === state.classId ? ' selected' : ''}>${esc(s.label)}</option>`)
    .join('');
  const ready = state.status === 'ready';
  root.innerHTML = `<div class="portal-panel report-panel">
    <h2>Báo cáo lớp học phần</h2>
    <div class="report-toolbar">
      <label for="report-class">Lớp học phần</label>
      <select id="report-class"><option value="">— Chọn lớp —</option>${options}</select>
      <button type="button" class="ui-btn" data-action="refresh">Tải lại</button>
      <button type="button" class="ui-btn" data-action="logout">Đăng xuất</button>
      ${exportButton({ action: 'csv', label: 'Tải CSV', disabled: !ready })}
      ${exportButton({ action: 'xlsx', label: 'Tải XLSX', disabled: !ready })}
    </div>
    <div id="report-notice"></div>
    <div id="report-result" aria-live="polite">${resultHtml()}</div>
  </div>`;
}

let wired = false;
function wire() {
  if (wired || !panel()) return;
  wired = true;
  panel().addEventListener('change', (e) => {
    if (e.target.id === 'report-class') loadReport(e.target.value);
  });
  panel().addEventListener('click', (e) => {
    const btn = e.target.closest('[data-action]');
    if (!btn || btn.disabled) return;
    const action = btn.dataset.action;
    if (action === 'csv' || action === 'xlsx') download(action);
    else if (action === 'refresh' || action === 'retry') loadReport();
    else if (action === 'logout') {
      clearSession();
      window.dispatchEvent(new Event('crms-session-changed'));
      render();
    }
  });
  panel().addEventListener('submit', async (e) => {
    if (e.target.id !== 'report-login') return;
    e.preventDefault();
    const f = e.target;
    const msg = await login(f.username.value.trim(), f.password.value);
    const box = document.getElementById('report-login-msg');
    if (box && msg) box.innerHTML = errorState(msg);
  });
}

/** Gọi khi tab được mở hoặc phiên đăng nhập thay đổi. */
export async function openReportTab() {
  wire();
  if (!getToken() || !canViewReport()) {
    state.requestSeq++;
    state.report = null;
    render();
    return;
  }
  render();
  try {
    await loadSections();
  } catch (err) {
    state.status = 'error';
    state.message = err.message;
  }
  if (!state.classId && state.sections.length) state.classId = state.sections[0].code;
  render();
  if (state.classId) await loadReport(state.classId);
}

export function syncReportTabState(activeTab) {
  const btn = document.getElementById('tab-btn-report');
  const section = panel();
  if (!btn || !section) return;
  btn.style.display = canViewReport() ? 'inline-block' : 'none';
  btn.classList.toggle('active', activeTab === 'report');
  btn.setAttribute('aria-selected', activeTab === 'report' ? 'true' : 'false');
  section.classList.toggle('active', activeTab === 'report');
}

function root_login_notice() {
  const root = panel();
  if (root) root.innerHTML = loginHtml('Phiên đăng nhập hết hạn hoặc không hợp lệ. Vui lòng đăng nhập lại.');
}
