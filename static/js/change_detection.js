function renderChangeResult(r) {
  const beforeImg = document.getElementById("beforePreviewImg");
  const afterImg = document.getElementById("afterPreviewImg");
  const beforeHeader = document.getElementById("beforeHeader");
  const afterHeader = document.getElementById("afterHeader");
  const beforeDateTag = document.getElementById("beforeDateTag");
  const afterDateTag = document.getElementById("afterDateTag");
  const pctEl = document.getElementById("cdPctDelta");
  const lossEl = document.getElementById("cdLossVal");
  const gainEl = document.getElementById("cdGainVal");
  const stableEl = document.getElementById("cdStableVal");
  const insightsEl = document.getElementById("keyInsightsList");

  const eYear = r.earlier_year || (r.earlier_date || "").slice(0, 4) || "Earlier";
  const lYear = r.later_year || (r.later_date || "").slice(0, 4) || "Later";

  if (beforeHeader) beforeHeader.textContent = `Satellite Image – ${eYear}`;
  if (afterHeader) afterHeader.textContent = `Satellite Image – ${lYear}`;
  if (beforeDateTag) beforeDateTag.textContent = r.earlier_date || "--";
  if (afterDateTag) afterDateTag.textContent = r.later_date || "--";
  if (beforeImg && r.before_image_path) beforeImg.src = r.before_image_path;
  if (afterImg && r.after_image_path) afterImg.src = r.after_image_path;

  const pct = Number(r.percentage_change || 0);
  const netPos = pct >= 0;
  if (pctEl) {
    pctEl.className = `font-mono-tabular ${netPos ? "text-green" : "text-red"}`;
    const trendSvg = netPos
      ? '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/></svg>'
      : '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 17 13.5 8.5 8.5 13.5 2 7"/><polyline points="16 17 22 17 22 11"/></svg>';
    pctEl.innerHTML = `<span>${netPos ? "+" : ""}${pct.toFixed(1)}%</span>${trendSvg}`;
  }

  if (lossEl) lossEl.textContent = `-${Number(r.loss_area || 0).toFixed(2)} km²`;
  if (gainEl) gainEl.textContent = `+${Number(r.gain_area || 0).toFixed(2)} km²`;
  if (stableEl) stableEl.textContent = `${Number(r.stable_area || 0).toFixed(2)} km²`;

  if (insightsEl) {
    const hotspots = r.sectorHotspots || [];
    const items = [
      `Mangrove cover changed by ${netPos ? "+" : ""}${pct.toFixed(1)}% between ${eYear} and ${lYear}.`,
      hotspots[0]
        ? `Main loss (${Number(hotspots[0].lossKm2 || hotspots[0].loss_km2 || 0).toFixed(2)} km²) is seen in ${String(hotspots[0].sector).split("—")[0].trim()}.`
        : `Total mangrove loss is ${Number(r.loss_area || 0).toFixed(2)} km² and gain is ${Number(r.gain_area || 0).toFixed(2)} km².`,
      "Immediate monitoring is recommended in affected coastal zones.",
    ];
    insightsEl.innerHTML = items
      .map((line) => `<li style="display: flex; align-items: flex-start; gap: 8px;"><span class="text-cyan">&bull;</span><span>${line}</span></li>`)
      .join("");
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  const earlierSel = document.getElementById("earlierSelect");
  const laterSel = document.getElementById("laterSelect");
  const btn = document.getElementById("analyzeChangesBtn");
  const btnLabel = document.getElementById("analyzeBtnLabel");
  const spinIcon = document.getElementById("analyzeSpinnerIcon");
  const errorBox = document.getElementById("cdErrorBox");

  const [obsRes, resultsRes] = await Promise.all([
    fetch("/api/change-detection/observations").then((r) => r.json()),
    fetch("/api/change-detection/results").then((r) => r.json()),
  ]);

  const obs = obsRes.observations || [];
  for (const o of obs) {
    earlierSel?.add(new Option(o.observation_date, o.product_id));
    laterSel?.add(new Option(o.observation_date, o.product_id));
  }

  const default2023 = obs.find((o) => Number(o.observation_year) === 2023)?.product_id;
  if (earlierSel && default2023) earlierSel.value = default2023;
  if (laterSel && obs.length > 1) laterSel.selectedIndex = obs.length - 1;

  if (resultsRes.results?.length) {
    const latest = resultsRes.results[0];
    if (earlierSel && latest.earlier_product_id) earlierSel.value = latest.earlier_product_id;
    if (laterSel && latest.later_product_id) laterSel.value = latest.later_product_id;
    renderChangeResult(latest);
  }

  btn?.addEventListener("click", async () => {
    btn.disabled = true;
    if (btnLabel) btnLabel.textContent = "Analyzing...";
    if (spinIcon) spinIcon.classList.add("spin");
    if (errorBox) errorBox.classList.add("hidden");

    try {
      const res = await fetch("/api/change-detection/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          earlier_product_id: earlierSel.value,
          later_product_id: laterSel.value,
        }),
      });
      const json = await res.json();
      if (!res.ok) {
        throw new Error(json.error || "Analysis failed");
      }
      if (json.result) {
        renderChangeResult(json.result);
      }
    } catch (err) {
      if (errorBox) {
        errorBox.textContent = err.message || "Change detection failed.";
        errorBox.classList.remove("hidden");
      }
    } finally {
      btn.disabled = false;
      if (btnLabel) btnLabel.textContent = "Analyze Changes";
      if (spinIcon) spinIcon.classList.remove("spin");
    }
  });
});
