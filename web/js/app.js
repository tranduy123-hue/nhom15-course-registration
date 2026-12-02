import { COURSES } from './data.js';
import {
  subscribe,
  setCurrentStudent,
  resetDemoData,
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
  selectedCourseId: COURSES[0]?.maMH || null,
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
}

function renderApp() {
  renderHeaderControls(uiState);
  renderInfoTab(switchTab);
  renderRegisterTab(uiState, renderApp, switchTab);
  renderTimetableTab(uiState, renderApp);
}

function init() {
  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.addEventListener('click', () => {
      switchTab(btn.dataset.tab);
    });
  });

  document.getElementById('btn-go-info')?.addEventListener('click', () => {
    switchTab('info');
  });

  document.getElementById('student-select')?.addEventListener('change', (e) => {
    setCurrentStudent(e.target.value);
    showToast('Đã chuyển tài khoản sinh viên.', 'info');
  });

  document.getElementById('btn-reset-demo')?.addEventListener('click', () => {
    resetDemoData();
    uiState.expandedShiftIds.clear();
    showToast('Đã khôi phục dữ liệu mẫu ban đầu.', 'success');
  });

  subscribe(renderApp);
  renderApp();
}

init();
