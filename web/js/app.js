import {
  subscribe,
  setCurrentStudent,
  loadFromApi,
  getCourses,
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
}

function renderApp() {
  const courses = getCourses();
  if (!uiState.selectedCourseId && courses.length > 0) {
    uiState.selectedCourseId = courses[0].maMH;
  }
  renderHeaderControls(uiState);
  renderInfoTab(switchTab);
  renderRegisterTab(uiState, renderApp, switchTab);
  renderTimetableTab(uiState, renderApp);
}

async function init() {
  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.addEventListener('click', () => {
      switchTab(btn.dataset.tab);
    });
  });

  document.getElementById('btn-go-info')?.addEventListener('click', () => {
    switchTab('info');
  });

  document.getElementById('student-select')?.addEventListener('change', async (e) => {
    await setCurrentStudent(e.target.value);
    showToast('Đã chuyển tài khoản sinh viên.', 'info');
  });

  subscribe(renderApp);
  renderApp();
  await loadFromApi();
}

init();
