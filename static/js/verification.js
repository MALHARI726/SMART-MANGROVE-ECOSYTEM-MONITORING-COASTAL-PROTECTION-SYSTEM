/* Verification panel: zoomed before/after maps, verify/reject, batch verify all, save notes */

window.VerificationModule = (function () {
  let beforeMap = null;
  let afterMap = null;
  let beforeLayer = null;
  let afterLayer = null;
  let activeAlert = null;

  function renderMiniMaps(alert) {
    const center = [alert.lat, alert.lng];
    const zoom = 14;
    const cells = alert.focus_cells || [];

    if (!beforeMap) {
      beforeMap = MangroveMap.createBaseMap("verifyMapBefore", center, zoom, { scrollWheelZoom: false });
      afterMap = MangroveMap.createBaseMap("verifyMapAfter", center, zoom, { scrollWheelZoom: false });
      if (beforeMap && afterMap) {
        MangroveMap.syncMaps(beforeMap.map, afterMap.map);
        document.getElementById("verifyBeforeIn").addEventListener("click", () => beforeMap.map.zoomIn());
        document.getElementById("verifyBeforeOut").addEventListener("click", () => beforeMap.map.zoomOut());
        document.getElementById("verifyBeforeReset").addEventListener("click", () => {
          if (activeAlert) beforeMap.map.setView([activeAlert.lat, activeAlert.lng], 14);
        });
        document.getElementById("verifyAfterIn").addEventListener("click", () => afterMap.map.zoomIn());
        document.getElementById("verifyAfterOut").addEventListener("click", () => afterMap.map.zoomOut());
        document.getElementById("verifyAfterReset").addEventListener("click", () => {
          if (activeAlert) afterMap.map.setView([activeAlert.lat, activeAlert.lng], 14);
        });
      }
    } else {
      beforeMap.map.setView(center, zoom, { animate: false });
      afterMap.map.setView(center, zoom, { animate: false });
    }

    if (beforeMap && afterMap) {
      if (beforeLayer) beforeMap.map.removeLayer(beforeLayer);
      if (afterLayer) afterMap.map.removeLayer(afterLayer);

      // Before map shows stable green canopy
      beforeLayer = MangroveMap.renderCells(
        beforeMap.map,
        cells.map((c) => ({ ...c, change_status: "stable" })),
        "mini-before"
      );
      // After map highlights red vegetation loss cells
      afterLayer = MangroveMap.renderCells(afterMap.map, cells, "mini-after");
    }
  }

  function applyAlertToDetail(alert) {
    activeAlert = alert;
    document.getElementById("detailArea").textContent = `${Number(alert.area_lost_km2).toFixed(2)} km²`;
    document.getElementById("detailType").textContent = alert.change_type;
    document.getElementById("detailConfidence").textContent = `${Number(alert.confidence_pct).toFixed(1)}%`;
    document.getElementById("detailDescription").textContent = alert.description;

    const badge = document.getElementById("detailStatusBadge");
    const statusLower = String(alert.status).toLowerCase();
    badge.className = `status-badge-lg status-${statusLower}`;
    badge.textContent =
      statusLower === "verified"
        ? "✓ Verified"
        : statusLower === "rejected"
        ? "× Rejected"
        : "Pending Review";

    const meta = document.getElementById("detailStatusMeta");
    if (alert.reviewed_by && alert.reviewed_date) {
      const verb = statusLower === "rejected" ? "Rejected" : "Confirmed";
      meta.textContent = `${verb} by ${alert.reviewed_by} on ${alert.reviewed_date}`;
    } else {
      meta.textContent = "Awaiting analyst verification";
    }

    document.getElementById("alertNotesInput").value = alert.notes || "";
    renderMiniMaps(alert);
  }

  async function loadAlertDetail(id) {
    try {
      const res = await MangroveApp.apiFetch(`/api/alerts/${id}`);
      applyAlertToDetail(res.alert);
    } catch (err) {
      MangroveApp.showToast(`Failed to load alert details: ${err.message}`, true);
    }
  }

  async function updateStatus(newStatus) {
    if (!activeAlert) return;
    try {
      const note = document.getElementById("alertNotesInput").value;
      const res = await MangroveApp.apiFetch(`/api/alerts/${activeAlert.id}/verify`, {
        method: "POST",
        body: JSON.stringify({
          status: newStatus,
          reviewer: "Coastal Analyst",
          comment: note,
        }),
      });
      applyAlertToDetail(res.alert);
      const filterEl = document.getElementById("alertFilterSelect");
      await window.AlertsModule.fetchAlerts(filterEl ? filterEl.value : "all", activeAlert.id);
      MangroveApp.showToast(`Alert marked as ${newStatus}.`);
    } catch (err) {
      MangroveApp.showToast(`Update failed: ${err.message}`, true);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const verifyBtn = document.getElementById("verifySingleBtn");
    const rejectBtn = document.getElementById("rejectSingleBtn");
    const saveNoteBtn = document.getElementById("saveNoteBtn");
    const verifyAllBtn = document.getElementById("verifyAllBtn");

    if (verifyBtn) verifyBtn.addEventListener("click", () => updateStatus("Verified"));
    if (rejectBtn) rejectBtn.addEventListener("click", () => updateStatus("Rejected"));

    if (saveNoteBtn) {
      saveNoteBtn.addEventListener("click", async () => {
        if (!activeAlert) return;
        const note = document.getElementById("alertNotesInput").value;
        try {
          const res = await MangroveApp.apiFetch(`/api/alerts/${activeAlert.id}/note`, {
            method: "POST",
            body: JSON.stringify({ note, reviewer: "Coastal Analyst" }),
          });
          activeAlert = { ...activeAlert, ...res.alert };
          MangroveApp.showToast("Reviewer note saved to SQLite.");
        } catch (err) {
          MangroveApp.showToast(`Failed to save note: ${err.message}`, true);
        }
      });
    }

    if (verifyAllBtn) {
      verifyAllBtn.addEventListener("click", async () => {
        try {
          const res = await MangroveApp.apiFetch("/api/alerts/verify-all", {
            method: "POST",
            body: JSON.stringify({ reviewer: "Coastal Analyst" }),
          });
          const filterEl = document.getElementById("alertFilterSelect");
          await window.AlertsModule.fetchAlerts(
            filterEl ? filterEl.value : "all",
            activeAlert ? activeAlert.id : null
          );
          MangroveApp.showToast(
            res.updated_count > 0
              ? `Verified ${res.updated_count} pending alert(s).`
              : "All alerts are already verified."
          );
        } catch (err) {
          MangroveApp.showToast(`Verify All failed: ${err.message}`, true);
        }
      });
    }
  });

  return { loadAlertDetail };
})();
