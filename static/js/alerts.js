window.selectedAlertId = null;
window.selectedAlertStatus = "Pending";

function getStatusPillInfo(status) {
  if (status === "Verified" || status === "Resolved") {
    return {
      cls: "verified",
      icon: '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>',
    };
  }
  if (status === "Under Review") {
    return {
      cls: "review",
      icon: '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
    };
  }
  return {
    cls: "pending",
    icon: '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>',
  };
}

window.loadAlerts = async function (filter = "All") {
  let url = "/api/alerts";
  if (filter !== "All") {
    const isSeverity = ["High", "Medium", "Low"].includes(filter);
    url = isSeverity
      ? `/api/alerts/filter?severity=${encodeURIComponent(filter)}`
      : `/api/alerts/filter?status=${encodeURIComponent(filter)}`;
  }
  const res = await fetch(url).then((r) => r.json());
  const container = document.getElementById("alertsListContainer");
  if (!container) return;

  const alerts = res.alerts || [];
  if (!alerts.length) {
    container.innerHTML = '<div class="sub-panel" style="padding: 32px; text-align: center; font-size: 12px; color: #A9BED4;">No alerts match this filter.</div>';
    return;
  }

  const activeItem = alerts.find((x) => x.id === window.selectedAlertId) || alerts[0];

  container.innerHTML = alerts
    .map((a) => {
      const sevCls = a.severity === "High" ? "high" : a.severity === "Medium" ? "medium" : "low";
      const stripCls = a.severity === "High" ? "strip-high" : a.severity === "Medium" ? "strip-medium" : "strip-low";
      const stInfo = getStatusPillInfo(a.status);
      const thumb = a.after_image_path || a.before_image_path || "/static/images/mangrove_logo.png";
      const isSelected = activeItem && activeItem.id === a.id;
      const areaText = a.area_change_km2 != null
        ? `~${Number(a.area_change_km2).toFixed(2)} km² lost in ${String(a.location || "").split("(")[0].trim()}`
        : (a.description || a.location);

      return `
        <button type="button" class="alert-item-card ${isSelected ? "selected" : ""}" data-alert-id="${a.id}">
          <span class="alert-left-strip ${stripCls}" aria-hidden="true"></span>
          <div class="alert-thumb-box">
            <img src="${thumb}" alt="${a.title}" />
          </div>
          <div style="flex: 1; min-width: 0;">
            <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px;">
              <span class="sev-pill ${sevCls}">${a.severity}</span>
              <span class="status-pill ${stInfo.cls}">${stInfo.icon}<span>${a.status}</span></span>
            </div>
            <div style="font-size: 14px; font-weight: 700; color: #F5F8FF; margin-top: 6px;" class="truncate">${a.title}</div>
            <div style="font-size: 12px; color: #A9BED4; margin-top: 2px;" class="truncate">${areaText}</div>
            <div style="display: flex; align-items: center; gap: 6px; font-size: 11px; color: rgba(169, 190, 212, 0.9); margin-top: 4px;" class="font-mono-tabular">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
              <span>${a.detection_date}</span>
            </div>
          </div>
        </button>
      `;
    })
    .join("");

  container.querySelectorAll("[data-alert-id]").forEach((card) => {
    card.addEventListener("click", () => {
      container.querySelectorAll("[data-alert-id]").forEach((el) => el.classList.remove("selected"));
      card.classList.add("selected");
      const id = Number(card.getAttribute("data-alert-id"));
      const item = alerts.find((x) => x.id === id);
      if (item && window.selectAlertForVerification) {
        window.selectAlertForVerification(item);
      }
    });
  });

  if (activeItem && window.selectAlertForVerification) {
    window.selectAlertForVerification(activeItem);
  }
};

document.addEventListener("DOMContentLoaded", () => {
  window.loadAlerts();
  document.getElementById("alertFilterSelect")?.addEventListener("change", (e) => {
    window.loadAlerts(e.target.value);
  });
  document.getElementById("btnViewAllAlerts")?.addEventListener("click", () => {
    const sel = document.getElementById("alertFilterSelect");
    if (sel) sel.value = "All";
    window.loadAlerts("All");
  });
});
