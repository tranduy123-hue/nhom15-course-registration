
function getAuthToken() {
  return (
    localStorage.getItem("dkmh_token") ||
    localStorage.getItem("access_token") ||
    localStorage.getItem("token") ||
    ""
  );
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