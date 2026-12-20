import { openReportTab, syncReportTabState } from './report-tab.js';
import {
  subscribe,
  setCurrentStudent,
  loadFromApi,
  getCourses,
  getAuthUser,
  login,
  registerAccount,
  logout,
} from './store.js';
import {
  renderHeaderControls,
  renderInfoTab,
  renderRegisterTab,
  renderTimetableTab,
  showToast,
} from './ui.js';

const uiState = {
  activeTab: 'info',
  authMode: 'login',
  selectedCourseId: null,
  selectedWeek: 1,
  expandedShiftIds: new Set(),
  filters: {
    search: '',
    faculty: 'ALL',
    category: 'ALL',
    mode: 'ALL',
  },
};

function switchTab(tabName) {
  uiState.activeTab = tabName;
  renderApp();
  if (tabName === 'admin') {
    loadAdminPanel();
  }
  if (tabName === 'report') {
    openReportTab();
  }
}

function updateAuthShell() {
  const authPortal = document.getElementById('auth-portal');
  const appShell = document.getElementById('app-shell');
  const user = getAuthUser();
  if (authPortal && appShell) {
    authPortal.style.display = user ? 'none' : 'flex';
    appShell.style.display = user ? 'flex' : 'none';
  }
  const userBadge = document.getElementById('auth-user-badge');
  if (userBadge) {
    userBadge.textContent = user ? `${user.full_name} (${user.role})` : '';
  }
}

function renderApp() {
  updateAuthShell();
  if (!getAuthUser()) return;

  const courses = getCourses();
  if (!uiState.selectedCourseId && courses.length > 0) {
    uiState.selectedCourseId = courses[0].maMH;
  }
  renderHeaderControls(uiState);
  renderInfoTab(switchTab);
  renderRegisterTab(uiState, renderApp, switchTab);
  renderTimetableTab(uiState, renderApp);
  syncAdminTabState();
  syncReportTabState(uiState.activeTab);
}

function initAuthForm() {
  const form = document.getElementById('auth-form');
  const fullNameWrap = document.getElementById('auth-fullname-wrap');
  const submitBtn = document.getElementById('auth-submit-btn');

  document.querySelectorAll('[data-auth-mode]').forEach((btn) => {
    btn.addEventListener('click', () => {
      uiState.authMode = btn.dataset.authMode;
      document.querySelectorAll('[data-auth-mode]').forEach((b) => {
        b.classList.toggle('active', b.dataset.authMode === uiState.authMode);
      });
      const isReg = uiState.authMode === 'register';
      if (fullNameWrap) fullNameWrap.style.display = isReg ? 'flex' : 'none';
      if (submitBtn) submitBtn.textContent = isReg ? 'Đăng ký tài khoản' : 'Đăng nhập';
    });
  });

  form?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const username = document.getElementById('auth-username').value.trim();
    const password = document.getElementById('auth-password').value;
    const fullName = document.getElementById('auth-fullname').value.trim();

    try {
      if (uiState.authMode === 'register') {
        await registerAccount(username, password, fullName || username);
        showToast('Đăng ký tài khoản thành công! Đang đăng nhập...', 'success');
      }
      await login(username, password);
      showToast('Đăng nhập thành công.', 'success');
      renderApp();
    } catch (err) {
      showToast(err.message || 'Thao tác thất bại.', 'error');
    }
  });
}

async function init() {
  initAuthForm();

  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.addEventListener('click', () => {
      switchTab(btn.dataset.tab);
    });
  });

  document.getElementById('btn-go-info')?.addEventListener('click', () => {
    switchTab('info');
  });

  document.getElementById('btn-logout')?.addEventListener('click', () => {
    logout();
    showToast('Đã đăng xuất.', 'info');
  });

  document.getElementById('student-select')?.addEventListener('change', async (e) => {
    await setCurrentStudent(e.target.value);
    showToast('Đã chuyển tài khoản sinh viên.', 'info');
  });

  subscribe(renderApp);
  renderApp();
  if (getAuthUser()) {
    await loadFromApi();
  }
}

init();
function getAuthHeaders() {
  const token =
    localStorage.getItem('access_token') || localStorage.getItem('token') || '';
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

function syncAdminTabState() {
  const adminBtn = document.getElementById('tab-btn-admin');
  const adminPanel = document.getElementById('tab-admin');
  if (!adminBtn || !adminPanel) return;

  let savedUser = {};
  try {
    savedUser = JSON.parse(localStorage.getItem('user') || '{}');
  } catch (_) {}

  const currentRole = String(
    savedUser.role ||
      localStorage.getItem('role') ||
      document.getElementById('student-select')?.value ||
      ''
  ).toUpperCase();

  const isAdmin = currentRole === 'ADMIN';
  adminBtn.style.display = isAdmin ? 'inline-block' : 'none';

  const isAdminTab = uiState.activeTab === 'admin';
  adminBtn.classList.toggle('active', isAdminTab);
  adminPanel.classList.toggle('active', isAdminTab);
}

async function loadAdminPanel() {
  const headers = getAuthHeaders();

  // 1. Tải cấu hình cổng đăng ký
  const winRes = await fetch('/api/admin/registration-window', { headers });
  if (winRes.ok) {
    const win = await winRes.json();
    document.getElementById('admin-reg-open').checked = Boolean(win.is_open);
    const statusEl = document.getElementById('reg-window-status');
    statusEl.textContent = win.is_open ? 'ĐANG MỞ' : 'ĐÃ ĐÓNG';
    statusEl.style.color = win.is_open ? 'green' : 'red';

    document.getElementById('admin-reg-start').value = win.start_time
      ? win.start_time.slice(0, 16)
      : '';
    document.getElementById('admin-reg-end').value = win.end_time
      ? win.end_time.slice(0, 16)
      : '';
  }

  // 2. Tải danh sách lớp học phần để chỉnh sửa
  const secRes = await fetch('/api/sections?semester=2026-1', { headers });
  if (secRes.ok) {
    const payload = await secRes.json();
    const sections = Array.isArray(payload) ? payload : payload.items || [];
    const tbody = document.getElementById('admin-sections-tbody');
    tbody.innerHTML = sections
      .map((s) => {
        const sid = s.section_id ?? s.id;
        return `
        <tr>
          <td>${sid}</td>
          <td>${s.section_code}</td>
          <td>${s.course_name || ''}</td>
          <td><input id="lec-${sid}" value="${s.lecturer || ''}" style="width: 140px;" /></td>
          <td><input id="room-${sid}" value="${s.room || ''}" style="width: 75px;" /></td>
          <td><input id="sch-${sid}" value="${s.schedule || ''}" style="width: 145px;" /></td>
          <td>
            ${s.enrolled_count} /
            <input type="number" id="cap-${sid}" value="${s.max_capacity}" min="1" style="width: 60px;" />
          </td>
          <td><button type="button" onclick="saveSectionEdit(${sid})">Lưu</button></td>
        </tr>`;
      })
      .join('');
  }
}

async function saveRegistrationWindow() {
  const is_open = document.getElementById('admin-reg-open').checked;
  const startVal = document.getElementById('admin-reg-start').value;
  const endVal = document.getElementById('admin-reg-end').value;

  const res = await fetch('/api/admin/registration-window', {
    method: 'PUT',
    headers: getAuthHeaders(),
    body: JSON.stringify({
      is_open,
      start_time: startVal ? new Date(startVal).toISOString() : null,
      end_time: endVal ? new Date(endVal).toISOString() : null,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    showToast(data.detail || 'Không thể cập nhật cổng đăng ký.', 'error');
    return;
  }
  showToast('Đã cập nhật cấu hình cổng đăng ký!', 'success');
  loadAdminPanel();
}

async function handleCreateSection(event) {
  event.preventDefault();
  const payload = {
    course_id: Number(document.getElementById('sec-course-id').value),
    section_code: document.getElementById('sec-code').value.trim(),
    max_capacity: Number(document.getElementById('sec-capacity').value),
    day: document.getElementById('sec-day').value.trim(),
    start: Number(document.getElementById('sec-start').value),
    end: Number(document.getElementById('sec-end').value),
    room: document.getElementById('sec-room').value.trim(),
    lecturer: document.getElementById('sec-lecturer').value.trim(),
  };

  const res = await fetch('/api/admin/sections', {
    method: 'POST',
    headers: getAuthHeaders(),
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    showToast(data.detail || 'Không thể tạo lớp học phần.', 'error');
    return;
  }
  showToast(`Đã mở lớp ${data.section_code} thành công!`, 'success');
  event.target.reset();
  loadAdminPanel();
}

async function saveSectionEdit(sectionId) {
  const payload = {
    lecturer: document.getElementById(`lec-${sectionId}`).value.trim(),
    room: document.getElementById(`room-${sectionId}`).value.trim(),
    schedule: document.getElementById(`sch-${sectionId}`).value.trim(),
    max_capacity: Number(document.getElementById(`cap-${sectionId}`).value),
  };

  const res = await fetch(`/api/admin/sections/${sectionId}`, {
    method: 'PUT',
    headers: getAuthHeaders(),
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    showToast(data.detail || 'Lỗi cập nhật lớp học phần.', 'error');
    return;
  }
  showToast('Đã cập nhật lớp học phần!', 'success');
  loadAdminPanel();
}

window.saveRegistrationWindow = saveRegistrationWindow;
window.handleCreateSection = handleCreateSection;
window.saveSectionEdit = saveSectionEdit;