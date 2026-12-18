/* Alerts list loading, filtering, selection, and full table modal */

window.AlertsModule = (function () {
  let allAlerts = [];
  let selectedId = null;

  function sevClass(sev) {
    const s = String(sev || "").toLowerCase();
    if (s === "high") return "sev-high";
    if (s === "medium") return "sev-medium";
    return "sev-low";
  }

  function statusClass(status) {
    const s = String(status || "").toLowerCase();
    if (s === "verified") return "status-verified";
    if (s === "rejected") return "status-rejected";
    return "status-pending";
  }

  function renderList(alerts) {
    const container = document.getElementById("alertsListContainer");
    if (!container) return;
    if (!alerts || alerts.length === 0) {
      container.innerHTML = `<div class="alert-row-skeleton">No alerts match the selected filter.</div>`;
      return;
    }

    container.innerHTML = alerts
      .map((a) => {
        const isSelected = a.id === selectedId ? "selected" : "";
        const statusIcon = a.status === "Verified" ? "✓ " : a.status === "Rejected" ? "× " : "";
        const thumbClass = a.severity === "Medium" ? "medium" : "";
        return `
        <button type="button" class="alert-list-card ${isSelected}" data-alert-id="${a.id}">
          <span class="alert-thumb ${thumbClass}" aria-hidden="true"></span>
          <span class="alert-card-body">
            <span class="alert-card-top">
              <span class="sev-tag ${sevClass(a.severity)}">${MangroveApp.escapeHtml(a.severity)}</span>
              <span class="status-tag ${statusClass(a.status)}">${statusIcon}${MangroveApp.escapeHtml(a.status)}</span>
            </span>
            <span class="alert-card-title">${MangroveApp.escapeHtml(a.title)}</span>
            <span class="alert-card-loc">~${Number(a.area_lost_km2).toFixed(2)} km² lost in ${MangroveApp.escapeHtml(a.sector)} &mdash; ${MangroveApp.escapeHtml(a.location_detail)}</span>
            <span class="alert-card-date mono">&#9719; ${MangroveApp.escapeHtml(a.detected_date)}</span>
          </span>
        </button>`;
      })
      .join("");

    container.querySelectorAll(".alert-list-card").forEach((card) => {
      card.addEventListener("click", () => {
        const id = Number(card.getAttribute("data-alert-id"));
        selectedId = id;
        container.querySelectorAll(".alert-list-card").forEach((c) => c.classList.remove("selected"));
        card.classList.add("selected");
        if (window.VerificationModule) {
          window.VerificationModule.loadAlertDetail(id);
        }
      });
    });
  }

  function renderFullTable(alerts) {
    const body = document.getElementById("allAlertsTableBody");
    if (!body) return;
    body.innerHTML = alerts
      .map(
        (a) => `
        <tr>
          <td class="mono">${MangroveApp.escapeHtml(a.alert_code)}</td>
          <td><strong>${MangroveApp.escapeHtml(a.title)}</strong></td>
          <td>${MangroveApp.escapeHtml(a.sector)}<br/><span class="muted-text small">${MangroveApp.escapeHtml(a.location_detail)}</span></td>
          <td><span class="sev-tag ${sevClass(a.severity)}">${MangroveApp.escapeHtml(a.severity)}</span></td>
          <td><span class="status-tag ${statusClass(a.status)}">${MangroveApp.escapeHtml(a.status)}</span></td>
          <td class="num">${Number(a.area_lost_km2).toFixed(2)}</td>
          <td class="mono">${MangroveApp.escapeHtml(a.detected_date)}</td>
          <td>${MangroveApp.escapeHtml(a.notes || "—")}</td>
        </tr>`
      )
      .join("");
  }

  async function fetchAlerts(filterValue = "all", preferredId = null) {
    let qs = "";
    if (filterValue.startsWith("status:")) {
      qs = `?status=${encodeURIComponent(filterValue.slice(7))}`;
    } else if (filterValue.startsWith("severity:")) {
      qs = `?severity=${encodeURIComponent(filterValue.slice(9))}`;
    }

    const data = await MangroveApp.apiFetch(`/api/alerts${qs}`);
    allAlerts = data.alerts || [];
    MangroveApp.updateNavPendingCount(data.counts.pending);

    if (preferredId && allAlerts.some((a) => a.id === preferredId)) {
      selectedId = preferredId;
    } else if (!selectedId || !allAlerts.some((a) => a.id === selectedId)) {
      selectedId = allAlerts.length > 0 ? allAlerts[0].id : null;
    }

    renderList(allAlerts);
    renderFullTable(allAlerts);

    if (selectedId && window.VerificationModule) {
      await window.VerificationModule.loadAlertDetail(selectedId);
    }
    return data;
  }

  function getSelectedId() {
    return selectedId;
  }

  document.addEventListener("DOMContentLoaded", () => {
    const filterEl = document.getElementById("alertFilterSelect");
    const params = new URLSearchParams(window.location.search);
    const paramAlert = params.get("alert") ? Number(params.get("alert")) : null;

    if (filterEl) {
      filterEl.addEventListener("change", () => fetchAlerts(filterEl.value));
    }

    const viewAllBtn = document.getElementById("viewAllAlertsModalBtn");
    if (viewAllBtn) {
      viewAllBtn.addEventListener("click", async () => {
        const res = await MangroveApp.apiFetch("/api/alerts");
        renderFullTable(res.alerts || []);
        MangroveApp.openModal("allAlertsModal");
      });
    }

    fetchAlerts("all", paramAlert).catch((err) => {
      MangroveApp.showToast(`Failed to load alerts: ${err.message}`, true);
    });
  });

  return { fetchAlerts, getSelectedId };
})();
