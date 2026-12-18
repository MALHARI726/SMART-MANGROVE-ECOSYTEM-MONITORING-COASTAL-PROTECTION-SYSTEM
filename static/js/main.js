/* Shared frontend utilities: API wrapper, toasts, modals, nav badge updates */

window.MangroveApp = (function () {
  function showToast(message, isError = false) {
    const region = document.getElementById("toastRegion");
    if (!region) return;
    const el = document.createElement("div");
    el.className = `toast${isError ? " error" : ""}`;
    el.textContent = message;
    region.appendChild(el);
    setTimeout(() => {
      el.remove();
    }, 3400);
  }

  function updateNavPendingCount(count) {
    const badge = document.getElementById("navPendingCount");
    if (!badge) return;
    badge.textContent = String(count);
    badge.setAttribute("data-count", String(count));
  }

  async function apiFetch(url, options = {}) {
    const resp = await fetch(url, {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.error || `Request failed (${resp.status})`);
    }
    return data;
  }

  function escapeHtml(value) {
    const div = document.createElement("div");
    div.textContent = value == null ? "" : String(value);
    return div.innerHTML;
  }

  function openModal(id) {
    const modal = document.getElementById(id);
    if (modal) modal.hidden = false;
  }

  function closeModal(id) {
    const modal = document.getElementById(id);
    if (modal) modal.hidden = true;
  }

  document.addEventListener("DOMContentLoaded", () => {
    const reportBtn = document.getElementById("openReportModalBtn");
    if (reportBtn) {
      reportBtn.addEventListener("click", () => openModal("reportModal"));
    }

    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(btn.getAttribute("data-close-modal")));
    });

    document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
      backdrop.addEventListener("click", (ev) => {
        if (ev.target === backdrop) backdrop.hidden = true;
      });
    });

    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        document.querySelectorAll(".modal-backdrop:not([hidden])").forEach((m) => {
          m.hidden = true;
        });
      }
    });
  });

  return { showToast, updateNavPendingCount, apiFetch, escapeHtml, openModal, closeModal };
})();
