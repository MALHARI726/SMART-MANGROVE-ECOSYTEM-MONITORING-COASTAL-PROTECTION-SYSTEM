document.addEventListener("DOMContentLoaded", async () => {
    const app = window.MangroveApp;
    const listEl = document.getElementById("alerts-list-container");
    const filterSelect = document.getElementById("alert-filter-select");
    const resetFilterBtn = document.getElementById("btn-reset-alert-filter");
    const verifyAllBtn = document.getElementById("btn-verify-all");
    const verifyBtn = document.getElementById("btn-verify-alert");
    const rejectBtn = document.getElementById("btn-reject-alert");
    const saveNoteBtn = document.getElementById("btn-save-note");
    const notesInput = document.getElementById("av-notes-input");

    let alertsCache = [];
    let selectedAlertId = null;

    const urlParams = new URLSearchParams(window.location.search);
    const initialId = parseInt(urlParams.get("id") || "0", 10);

    function sevBadgeClass(sev) {
        if (sev === "High") return "badge-high";
        if (sev === "Medium") return "badge-medium";
        return "badge-low";
    }

    function statusBadgeClass(st) {
        if (st === "Verified") return "badge-verified";
        if (st === "Rejected") return "badge-rejected";
        return "badge-pending";
    }

    function statusLabel(st) {
        if (st === "Verified") return "✓ Verified";
        if (st === "Rejected") return "Rejected";
        return "Pending";
    }

    function renderInspector(alert) {
        if (!alert) return;
        selectedAlertId = alert.id;

        document.getElementById("av-before-label").textContent = `Before (${alert.before_year})`;
        document.getElementById("av-after-label").textContent = `After (${alert.after_year})`;
        document.getElementById("av-before-img").src = alert.before_image_path || "";
        document.getElementById("av-after-img").src = alert.after_image_path || "";

        document.getElementById("av-area-change").textContent = `${Number(alert.area_change_km2).toFixed(2)} km²`;
        document.getElementById("av-change-type").textContent = alert.change_type || "Mangrove Loss";
        document.getElementById("av-confidence").textContent = `${Number(alert.confidence_pct).toFixed(1)}%`;

        const badge = document.getElementById("av-status-badge");
        badge.className = `badge ${statusBadgeClass(alert.status)}`;
        badge.textContent = statusLabel(alert.status);

        const actionWord =
            alert.status === "Verified"
                ? "Confirmed by analyst on"
                : alert.status === "Rejected"
                ? "Rejected by analyst on"
                : "Pending analyst review since";
        document.getElementById("av-updated-date").textContent = `${actionWord} ${app.formatDisplayDate(alert.updated_at)}`;
        notesInput.value = alert.notes || "";

        document.querySelectorAll(".alert-card").forEach((card) => {
            card.classList.toggle("selected", Number(card.dataset.alertId) === selectedAlertId);
        });
    }

    function renderList() {
        if (!alertsCache.length) {
            listEl.innerHTML = `<div class="inner-box text-muted">No alerts match the selected filter.</div>`;
            return;
        }

        listEl.innerHTML = alertsCache
            .map((al) => {
                const sevCls = `sev-${(al.severity || "low").toLowerCase()}`;
                const selectedCls = al.id === selectedAlertId ? "selected" : "";
                return `
                <div class="alert-card ${sevCls} ${selectedCls}" data-alert-id="${al.id}" role="button" tabindex="0">
                    <img class="alert-thumb" src="${app.escapeHtml(al.after_image_path || al.before_image_path || "")}" alt="${app.escapeHtml(al.sector_name)}">
                    <div style="flex:1; min-width:0;">
                        <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:5px;">
                            <span class="badge ${sevBadgeClass(al.severity)}">${app.escapeHtml(al.severity)}</span>
                            <span class="badge ${statusBadgeClass(al.status)}">${statusLabel(al.status)}</span>
                        </div>
                        <div style="font-size:13.5px; font-weight:700; color:var(--text-primary); margin-bottom:3px;">${app.escapeHtml(al.title)}</div>
                        <div class="text-muted" style="font-size:12px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                            ${app.escapeHtml(al.description)}
                        </div>
                        <div class="text-muted tabular-nums" style="font-size:11.5px; margin-top:5px;">
                            ◷ ${app.escapeHtml(al.detection_date)}
                        </div>
                    </div>
                </div>`;
            })
            .join("");

        listEl.querySelectorAll(".alert-card").forEach((card) => {
            const pick = () => {
                const id = Number(card.dataset.alertId);
                const found = alertsCache.find((a) => a.id === id);
                if (found) renderInspector(found);
            };
            card.addEventListener("click", pick);
            card.addEventListener("keydown", (e) => {
                if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    pick();
                }
            });
        });
    }

    async function loadAlerts(filterVal = "all") {
        try {
            const res = await app.fetchJson(`/api/alerts?filter=${encodeURIComponent(filterVal)}`);
            alertsCache = res.alerts || [];
            if (alertsCache.length) {
                const preferred =
                    alertsCache.find((a) => a.id === selectedAlertId) ||
                    alertsCache.find((a) => a.id === initialId) ||
                    alertsCache[0];
                selectedAlertId = preferred.id;
                renderList();
                renderInspector(preferred);
            } else {
                selectedAlertId = null;
                renderList();
            }
        } catch (err) {
            app.showToast(err.message);
        }
    }

    filterSelect?.addEventListener("change", () => loadAlerts(filterSelect.value));
    resetFilterBtn?.addEventListener("click", () => {
        filterSelect.value = "all";
        loadAlerts("all");
    });

    async function submitVerification(status) {
        if (!selectedAlertId) return;
        try {
            const res = await app.fetchJson(`/api/alerts/${selectedAlertId}/verify`, {
                method: "POST",
                body: JSON.stringify({ status, notes: notesInput.value }),
            });
            const updated = res.alert;
            alertsCache = alertsCache.map((a) => (a.id === updated.id ? updated : a));
            renderList();
            renderInspector(updated);
            app.showToast(`Alert marked as ${status}.`);
        } catch (err) {
            app.showToast(err.message);
        }
    }

    verifyBtn?.addEventListener("click", () => submitVerification("Verified"));
    rejectBtn?.addEventListener("click", () => submitVerification("Rejected"));

    saveNoteBtn?.addEventListener("click", async () => {
        if (!selectedAlertId) return;
        try {
            const res = await app.fetchJson(`/api/alerts/${selectedAlertId}/note`, {
                method: "POST",
                body: JSON.stringify({ notes: notesInput.value }),
            });
            const updated = res.alert;
            alertsCache = alertsCache.map((a) => (a.id === updated.id ? updated : a));
            renderInspector(updated);
            app.showToast("Analyst note saved to SQLite.");
        } catch (err) {
            app.showToast(err.message);
        }
    });

    verifyAllBtn?.addEventListener("click", async () => {
        try {
            const res = await app.fetchJson("/api/alerts/verify-all", { method: "POST" });
            app.showToast(`Verified ${res.verified_count} pending alert(s).`);
            await loadAlerts(filterSelect.value);
        } catch (err) {
            app.showToast(err.message);
        }
    });

    await loadAlerts("all");
});
