// Component dùng chung (bảng, trạng thái tải/trống/lỗi, nút xuất) cho các tab.
// Tất cả đều trả về chuỗi HTML đã escape; dữ liệu người dùng luôn đi qua esc().

export function esc(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function loadingState(message = 'Đang tải dữ liệu…') {
  return `<div class="ui-state ui-loading" role="status" aria-live="polite">${esc(message)}</div>`;
}

export function emptyState(message = 'Không có dữ liệu.') {
  return `<div class="ui-state ui-empty">${esc(message)}</div>`;
}

export function errorState(message, retryAction = '') {
  const retry = retryAction
    ? ` <button type="button" class="ui-btn" data-action="${esc(retryAction)}">Thử lại</button>`
    : '';
  return `<div class="ui-state ui-error" role="alert">${esc(message)}${retry}</div>`;
}

/** columns: [{ key, label, render?(row, index) }] */
export function dataTable(columns, rows, { caption = '' } = {}) {
  const head = columns.map((c) => `<th scope="col">${esc(c.label)}</th>`).join('');
  const body = rows
    .map(
      (row, i) =>
        `<tr>${columns
          .map((c) => `<td>${esc(c.render ? c.render(row, i) : row[c.key])}</td>`)
          .join('')}</tr>`
    )
    .join('');
  return `<div class="ui-table-wrap"><table class="ui-table">${
    caption ? `<caption class="sr-only">${esc(caption)}</caption>` : ''
  }<thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

export function exportButton({ action, label, disabled = false }) {
  return `<button type="button" class="ui-btn ui-btn-export" data-action="${esc(action)}"${
    disabled ? ' disabled' : ''
  }>${esc(label)}</button>`;
}
