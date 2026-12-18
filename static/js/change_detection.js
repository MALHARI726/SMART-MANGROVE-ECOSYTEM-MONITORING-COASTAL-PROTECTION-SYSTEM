/* Change Detection page: synchronized dual maps, baseline selector, NDVI upload, trend chart */

document.addEventListener("DOMContentLoaded", async () => {
  let mapBefore = null;
  let mapAfter = null;
  let beforeCellsLayer = null;
  let afterCellsLayer = null;
  let beforeVisible = true;
  let afterVisible = true;
  let trendChart = null;
  let defaultCenter = [19.115, 72.974];
  let defaultZoom = 12;

  const startSelect = document.getElementById("startDateSelect");
  const endSelect = document.getElementById("endDateSelect");

  function renderTrendChart(rows) {
    const canvas = document.getElementById("changeTrendChart");
    if (!canvas || typeof Chart === "undefined") return;
    if (trendChart) trendChart.destroy();

    const valueLabelsPlugin = {
      id: "valueLabels",
      afterDatasetsDraw(chart) {
        const { ctx } = chart;
        ctx.save();
        ctx.font = '600 11px "IBM Plex Mono", monospace';
        ctx.fillStyle = "#102a20";
        ctx.textAlign = "center";
        chart.getDatasetMeta(0).data.forEach((point, i) => {
          const val = chart.data.datasets[0].data[i];
          ctx.fillText(`${Number(val).toFixed(1)} km²`, point.x, point.y - 10);
        });
        ctx.restore();
      },
    };

    trendChart = new Chart(canvas, {
      type: "line",
      data: {
        labels: rows.map((r) => String(r.year)),
        datasets: [
          {
            data: rows.map((r) => r.total_coverage_km2),
            borderColor: "#15803d",
            borderWidth: 2.5,
            tension: 0.25,
            pointRadius: 4,
            pointBackgroundColor: "#15803d",
            fill: false,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        layout: { padding: { top: 24, right: 26, left: 22 } },
        plugins: { legend: { display: false } },
        scales: {
          y: {
            min: 40,
            max: 78,
            grid: { color: "#e6efea" },
            ticks: { color: "#6c857b", font: { size: 11 } },
          },
          x: {
            grid: { display: false },
            ticks: { color: "#4e695e", font: { size: 11.5 } },
          },
        },
      },
      plugins: [valueLabelsPlugin],
    });
  }

  function updateSummary(data) {
    document.getElementById("leftMapLabel").textContent = `Map View – ${data.start.year}`;
    document.getElementById("leftMapDate").textContent = data.start.observation_date;
    document.getElementById("rightMapLabel").textContent = `Map View – ${data.end.year}`;
    document.getElementById("rightMapDate").textContent = data.end.observation_date;

    const sign = data.change_pct >= 0 ? "+" : "";
    const arrow = data.change_pct >= 0 ? "↗" : "↘";
    const pctEl = document.getElementById("changeBigPct");
    pctEl.textContent = `${sign}${Number(data.change_pct).toFixed(1)}% ${arrow}`;
    pctEl.style.color = data.change_pct >= 0 ? "#16a34a" : "#dc2626";

    document.getElementById("changeAreaLost").textContent = `-${Number(data.area_lost_km2).toFixed(2)} km²`;
    document.getElementById("changeAreaGained").textContent = `+${Number(data.area_gained_km2).toFixed(2)} km²`;
    document.getElementById("changeStableArea").textContent = `${Number(data.stable_area_km2).toFixed(2)} km²`;

    const insightsEl = document.getElementById("changeInsightsList");
    insightsEl.innerHTML = (data.insights || [])
      .map((item) => `<li>${MangroveApp.escapeHtml(item)}</li>`)
      .join("");

    renderTrendChart(data.trend || []);
  }

  async function loadAnalysis(showToastOnDone = false) {
    const start = startSelect.value;
    const end = endSelect.value;
    try {
      const data = await MangroveApp.apiFetch(
        `/api/change-detection?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`
      );
      updateSummary(data);

      const mapPayload = data.map;
      defaultCenter = mapPayload.center;
      defaultZoom = mapPayload.zoom;

      if (!mapBefore) {
        mapBefore = MangroveMap.createBaseMap("compareMapBefore", defaultCenter, defaultZoom);
        mapAfter = MangroveMap.createBaseMap("compareMapAfter", defaultCenter, defaultZoom);
        if (mapBefore && mapAfter) {
          MangroveMap.renderBoundaries(mapBefore.map, mapPayload.boundaries);
          MangroveMap.renderBoundaries(mapAfter.map, mapPayload.boundaries);
          beforeCellsLayer = MangroveMap.renderCells(mapBefore.map, mapPayload.cells, "before");
          afterCellsLayer = MangroveMap.renderCells(mapAfter.map, mapPayload.cells, "after");
          MangroveMap.syncMaps(mapBefore.map, mapAfter.map);

          document.querySelectorAll("[data-zoom]").forEach((btn) => {
            btn.addEventListener("click", () => {
              const act = btn.getAttribute("data-zoom");
              if (act === "before-in") mapBefore.map.zoomIn();
              if (act === "before-out") mapBefore.map.zoomOut();
              if (act === "before-reset") mapBefore.map.setView(defaultCenter, defaultZoom);
              if (act === "after-in") mapAfter.map.zoomIn();
              if (act === "after-out") mapAfter.map.zoomOut();
              if (act === "after-reset") mapAfter.map.setView(defaultCenter, defaultZoom);
            });
          });

          document.getElementById("toggleBeforeLayerBtn").addEventListener("click", () => {
            beforeVisible = !beforeVisible;
            if (beforeVisible) mapBefore.map.addLayer(beforeCellsLayer);
            else mapBefore.map.removeLayer(beforeCellsLayer);
          });

          document.getElementById("toggleAfterLayerBtn").addEventListener("click", () => {
            afterVisible = !afterVisible;
            if (afterVisible) mapAfter.map.addLayer(afterCellsLayer);
            else mapAfter.map.removeLayer(afterCellsLayer);
          });
        }
      }
      if (showToastOnDone) {
        MangroveApp.showToast(`Change analysis updated (${data.start.year} → ${data.end.year}).`);
      }
    } catch (err) {
      MangroveApp.showToast(`Failed to analyze period: ${err.message}`, true);
    }
  }

  document.getElementById("analyzeChangesBtn").addEventListener("click", () => loadAnalysis(true));
  document.getElementById("openRestorationModalBtn").addEventListener("click", () => {
    MangroveApp.openModal("restorationModal");
  });
  document.getElementById("openUploadNdviBtn").addEventListener("click", () => {
    MangroveApp.openModal("uploadNdviModal");
  });

  // NDVI Upload Handler
  const form = document.getElementById("ndviUploadForm");
  const resultBox = document.getElementById("ndviUploadResult");
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const input = document.getElementById("ndviFileInput");
    const file = input.files && input.files[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = async () => {
      try {
        const base64 = String(reader.result).split(",")[1] || "";
        const res = await MangroveApp.apiFetch("/api/upload-ndvi", {
          method: "POST",
          body: JSON.stringify({ filename: file.name, content_b64: base64 }),
        });
        resultBox.hidden = false;
        resultBox.classList.remove("error");
        resultBox.textContent = res.upload.summary || "File processed successfully.";
        MangroveApp.showToast("NDVI file analyzed and saved to SQLite.");
      } catch (err) {
        resultBox.hidden = false;
        resultBox.classList.add("error");
        resultBox.textContent = err.message;
      }
    };
    reader.readAsDataURL(file);
  });

  await loadAnalysis(false);
});
