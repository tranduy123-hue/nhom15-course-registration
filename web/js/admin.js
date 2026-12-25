
function getAuthToken() {
  return document.getElementById("admin-app")?.dataset.token || "";
}

function adminHeaders(extraHeaders = {}) {
  const token = getAuthToken();
  const headers = {
    "Content-Type": "application/json",
    ...extraHeaders,
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  return headers;
}

async function fetchAdminSections() {
  const res = await fetch("/api/admin/sections", {
    method: "GET",
    headers: adminHeaders(),
  });
  if (!res.ok) {
    throw new Error(`Không thể tải danh sách lớp (${res.status})`);
  }
  return res.json();
}

async function createAdminSection(payload) {
  const res = await fetch("/api/admin/sections", {
    method: "POST",
    headers: adminHeaders(),
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Tạo lớp thất bại (${res.status})`);
  }
  return data;
}

async function updateAdminSection(sectionId, payload, version) {
  const headers = adminHeaders();
  if (version !== undefined && version !== null) {
    headers["If-Match"] = String(version);
  }
  const res = await fetch(`/api/admin/sections/${sectionId}`, {
    method: "PUT",
    headers,
    body: JSON.stringify({ ...payload, version }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Cập nhật lớp thất bại (${res.status})`);
  }
  return data;
}

async function deleteAdminSection(sectionId, version) {
  if (!confirm("Bạn có chắc chắn muốn xóa lớp học phần này không?")) {
    return null;
  }
  const headers = adminHeaders();
  if (version !== undefined && version !== null) {
    headers["If-Match"] = String(version);
  }
  const query =
    version !== undefined && version !== null
      ? `?version=${encodeURIComponent(version)}`
      : "";
  const res = await fetch(`/api/admin/sections/${sectionId}${query}`, {
    method: "DELETE",
    headers,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Xóa lớp thất bại (${res.status})`);
  }
  return data;
}

async function fetchRegistrationWindow() {
  const res = await fetch("/api/admin/registration-window", {
    method: "GET",
    headers: adminHeaders(),
  });
  if (!res.ok) {
    throw new Error(`Không thể tải khung đăng ký (${res.status})`);
  }
  return res.json();
}

async function updateRegistrationWindow(payload) {
  const res = await fetch("/api/admin/registration-window", {
    method: "PUT",
    headers: adminHeaders(),
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Cập nhật khung đăng ký thất bại (${res.status})`);
  }
  return data;
}

window.AdminAPI = {
  getAuthToken,
  adminHeaders,
  fetchAdminSections,
  createAdminSection,
  updateAdminSection,
  deleteAdminSection,
  fetchRegistrationWindow,
  updateRegistrationWindow,
};
function initAdminSections(app) {
  const find = (id) => app.querySelector("#" + id);
  const form = find("create-form");
  const course = find("sec-course");
  const code = find("sec-code");
  const table = find("admin-sections-tbody");
  const notice = find("admin-notice");
  const submit = form.querySelector('button[type="submit"]');
  const cancel = find("sec-cancel-edit");
  const sectionStatus = find("sections-status");
  const fields = {
    max_capacity: find("sec-capacity"), day: find("sec-day"),
    start: find("sec-start"), end: find("sec-end"),
    room: find("sec-room"), lecturer: find("sec-lecturer"),
  };
  let editing = null;
  let busy = false;
  let coursesReady = false;

  function beginEdit(section) {
    editing = section;
    course.value = String(section.course_id);
    code.value = section.section_code;
    fields.max_capacity.value = section.max_capacity;
    fields.day.selectedIndex = (section.day_of_week + 5) % 7;
    fields.start.value = section.start_period;
    fields.end.value = section.end_period;
    fields.room.value = section.room;
    fields.lecturer.value = section.lecturer;
    course.disabled = code.disabled = true;
    submit.textContent = "Lưu lớp";
    cancel.hidden = false;
    fields.room.focus();
  }

  function resetForm() {
    editing = null;
    form.reset();
    course.disabled = code.disabled = false;
    submit.textContent = "Tạo lớp";
    cancel.hidden = true;
  }

  async function refreshSections() {
    const sections = await fetchAdminSections();
    const rows = sections.map((section) => {
      const row = document.createElement("tr");
      for (const value of [
        section.section_id, section.section_code, section.course_name,
        section.lecturer, section.room, section.schedule,
        section.enrolled_count + "/" + section.max_capacity,
      ]) {
        row.insertCell().textContent = value ?? "";
      }
      const actions = row.insertCell();
      const edit = document.createElement("button");
      edit.type = "button";
      edit.textContent = "Sửa";
      edit.addEventListener("click", () => { if (!busy) beginEdit(section); });
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "Xóa";
      remove.addEventListener("click", () => mutate(
        () => deleteAdminSection(section.section_id, section.version), "Đã xóa lớp.",
      ));
      actions.append(edit, " ", remove);
      return row;
    });
    table.replaceChildren(...rows);
    sectionStatus.textContent = sections.length ? "" : "Chưa có lớp học phần.";
  }

  async function mutate(action, message) {
    if (busy || !coursesReady) return;
    busy = true;
    submit.disabled = cancel.disabled = true;
    notice.textContent = "Đang lưu…";
    try {
      const result = await action();
      notice.textContent = result ? message : "";
      if (result) resetForm();
    } catch (error) {
      notice.textContent = error.message;
    } finally {
      try {
        await refreshSections();
      } catch (error) {
        sectionStatus.textContent = error.message;
      }
      busy = false;
      submit.disabled = cancel.disabled = false;
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const details = {
      max_capacity: fields.max_capacity.valueAsNumber,
      day: fields.day.value, start: fields.start.valueAsNumber, end: fields.end.valueAsNumber,
      room: fields.room.value.trim(), lecturer: fields.lecturer.value.trim(),
    };
    if (editing) {
      const { section_id, version } = editing;
      void mutate(() => updateAdminSection(section_id, details, version), "Đã lưu lớp.");
    } else {
      const payload = { ...details, course_id: Number(course.value), section_code: code.value.trim() };
      void mutate(() => createAdminSection(payload), "Đã tạo lớp.");
    }
  });
  cancel.addEventListener("click", resetForm);
  sectionStatus.textContent = "Đang tải danh sách lớp…";
  void refreshSections().catch((error) => { sectionStatus.textContent = error.message; });
  void fetch("/api/courses").then(async (response) => {
    if (!response.ok) throw new Error("Không thể tải danh sách môn học.");
    const courses = await response.json();
    course.replaceChildren(...courses.map((item) =>
      new Option(item.course_code + " — " + item.course_name, String(item.id)),
    ));
    coursesReady = courses.length > 0;
    submit.disabled = !coursesReady;
  }).catch((error) => { notice.textContent = error.message; });
}

const adminApp = document.getElementById("admin-app");
if (adminApp) initAdminSections(adminApp);

function initRegistrationWindow(app) {
  const form = app.querySelector("#window-form");
  const isOpen = app.querySelector("#admin-reg-open");
  const start = app.querySelector("#admin-reg-start");
  const end = app.querySelector("#admin-reg-end");
  const status = app.querySelector("#reg-window-status");
  const submit = form.querySelector('button[type="submit"]');
  let saved = null;
  let busy = false;

  function localValue(value) {
    if (!value) return "";
    const normalized = value.replace(" ", "T");
    const zoned = /(?:Z|[+-]\d\d:\d\d)$/.test(normalized) ? normalized : normalized + "Z";
    const date = new Date(zoned);
    if (Number.isNaN(date.valueOf())) return "";
    date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
    return date.toISOString().slice(0, 16);
  }

  function render(value) {
    saved = value;
    isOpen.checked = value.is_open;
    start.value = localValue(value.start_time);
    end.value = localValue(value.end_time);
    status.textContent = value.is_open ? "Cổng được bật." : "Cổng đã đóng.";
  }

  function timestamp(field, previous) {
    if (field.value === localValue(previous)) return previous;
    return field.value ? new Date(field.value).toISOString() : null;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!saved || busy) return;
    busy = true;
    submit.disabled = true;
    status.textContent = "Đang lưu…";
    try {
      render(await updateRegistrationWindow({
        is_open: isOpen.checked,
        start_time: timestamp(start, saved.start_time),
        end_time: timestamp(end, saved.end_time),
      }));
      status.textContent = "Đã lưu. " + status.textContent;
    } catch (error) {
      status.textContent = error.message;
    } finally {
      busy = false;
      submit.disabled = false;
    }
  });

  status.textContent = "Đang tải trạng thái cổng…";
  void fetchRegistrationWindow().then((value) => {
    render(value);
    submit.disabled = false;
  }).catch((error) => { status.textContent = error.message; });
}

if (adminApp) initRegistrationWindow(adminApp);
