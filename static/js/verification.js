window.selectAlertForVerification = function (alert) {
  window.selectedAlertId = alert.id;
  window.selectedAlertStatus = alert.status || "Pending";
  const details = document.getElementById("changeDetailsBox");
  const statusPill = document.getElementById("verificationStatusPill");
  const metaText = document.getElementById("verifiedMetaText");
  const notes = document.getElementById("verificationNotes");
  const beforeImg = document.getElementById("verifyBeforeImg");
  const afterImg = document.getElementById("verifyAfterImg");
  const beforeLabel = document.getElementById("beforeLabel");
  const afterLabel = document.getElementById("afterLabel");

  const dsText = alert.related_dataset || alert.description || "";
  const yearMatch = dsText.match(/20\d{2}/);
  const earlierYear = yearMatch ? yearMatch[0] : "2023";
  const laterYear = (alert.detection_date || "").slice(0, 4) || "2026";
  if (beforeLabel) beforeLabel.textContent = `Before (${earlierYear})`;
  if (afterLabel) afterLabel.textContent = `After (${laterYear})`;

  const areaStr = alert.area_change_km2 != null ? `${Number(alert.area_change_km2).toFixed(2)} km²` : "--";
  const typeStr = alert.change_type || "Mangrove Loss";
  const confStr = alert.model_confidence != null ? `${Number(alert.model_confidence).toFixed(1)}%` : "--";

  if (details) {
    details.innerHTML = `
      <div style="display: flex; justify-content: space-between;">
        <span class="text-muted">Area of Change</span>
        <span class="font-mono-tabular text-white" style="font-weight: 600;">: ${areaStr}</span>
      </div>
      <div style="display: flex; justify-content: space-between;">
        <span class="text-muted">Change Type</span>
        <span class="text-white" style="font-weight: 600;">: ${typeStr}</span>
      </div>
      <div style="display: flex; justify-content: space-between;">
        <span class="text-muted">Confidence</span>
        <span class="font-mono-tabular text-white" style="font-weight: 600;">: ${confStr}</span>
      </div>
    `;
  }

  if (statusPill) {
    statusPill.textContent = alert.status;
    const cls = (alert.status === "Verified" || alert.status === "Resolved")
      ? "verified"
      : alert.status === "Under Review"
      ? "review"
      : "pending";
    statusPill.className = `status-pill ${cls}`;
  }

  if (metaText) {
    if (alert.verified_at) {
      const formatted = new Date(alert.verified_at).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
      });
      metaText.textContent = `Updated on ${formatted}`;
    } else {
      metaText.textContent = "Awaiting review";
    }
  }

  if (notes) notes.value = alert.notes || "";
  if (beforeImg) beforeImg.src = alert.before_image_path || "/static/images/mangrove_logo.png";
  if (afterImg) afterImg.src = alert.after_image_path || "/static/images/mangrove_logo.png";
};

async function submitVerification(status) {
  if (!window.selectedAlertId) return;
  const notes = document.getElementById("verificationNotes")?.value || "";
  await fetch("/api/verification/update", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      alert_id: window.selectedAlertId,
      status,
      notes,
      analyst_name: "Analyst",
    }),
  });
  const filterVal = document.getElementById("alertFilterSelect")?.value || "All";
  if (window.loadAlerts) window.loadAlerts(filterVal);
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("btnMarkVerified")?.addEventListener("click", () => submitVerification("Verified"));
  document.getElementById("btnMarkRejected")?.addEventListener("click", () => submitVerification("Rejected"));
  document.getElementById("btnSaveNote")?.addEventListener("click", () => {
    submitVerification(window.selectedAlertStatus || "Pending");
  });
  document.getElementById("btnVerifyAll")?.addEventListener("click", async () => {
    await fetch("/api/verification/verify-all", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ analyst_name: "Analyst" }),
    });
    const filterVal = document.getElementById("alertFilterSelect")?.value || "All";
    if (window.loadAlerts) window.loadAlerts(filterVal);
  });
});
