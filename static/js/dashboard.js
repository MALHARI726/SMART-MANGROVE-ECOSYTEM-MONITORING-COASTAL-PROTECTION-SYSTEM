/* Overview Dashboard interactivity: live map, trend chart, donut, telemetry refresh, alerts, tabs */

document.addEventListener("DOMContentLoaded", async () => {
  const REC_CONTENT = {
    prevention: [
      "Monitor high-risk creek edges regularly.",
      "Protect urban-adjacent mangrove buffers.",
      "Replant native mangroves in degraded mudflats.",
    ],
    officer: [
      "Prioritize field patrol along Northern Creek (Airoli / Mulund Marsh).",
      "Cross-check pending Sentinel-2 decline alerts within 72 hours.",
      "Enforce CRZ buffer demarcation near Rabale–Ghansoli eastern fringe.",
    ],
    individual: [
      "Report illegal debris dumping near creek edges to local ward offices.",
      "Support Thane Creek Flamingo Sanctuary awareness and clean-up drives.",
      "Avoid disturbing intertidal mudflats where native saplings regenerate.",
    ],
  };

  let trendChart = null;
  let donutChart = null;
  let mapInstance = null;
  let layers = {};

  // Recommendation tab switching
  const recList = document.getElementById("recList");
  document.querySelectorAll("[data-rec-tab]").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll("[data-rec-tab]").forEach((t) => {
        t.classList.remove("active");
        t.setAttribute("aria-selected", "false");
      });
      tab.classList.add("active");
      tab.setAttribute("aria-selected", "true");
      const key = tab.getAttribute("data-rec-tab");
      const items = REC_CONTENT[key] || REC_CONTENT.prevention;
      recList.innerHTML = items.map((txt) => `<li>${MangroveApp.escapeHtml(txt)}</li>`).join("");
    });
  });

  function renderEnvironment(env) {
    if (!env) return;
    document.getElementById("envTemp").textContent =
      env.temperature_c != null ? `${Number(env.temperature_c).toFixed(1)} °C` : "N/A";
    document.getElementById("envSeaLevel").textContent =
      env.sea_level_m != null ? `${Number(env.sea_level_m).toFixed(2)} m` : "N/A";
    document.getElementById("envRain").textContent =
      env.rainfall_mm != null
        ? `${Number.isInteger(Number(env.rainfall_mm)) ? env.rainfall_mm : Number(env.rainfall_mm).toFixed(1)} mm`
        : "N/A";
    document.getElementById("envSourceLine").textContent =
      `Open-Meteo: ${env.open_meteo_status} · Marine: ${env.marine_status} · Copernicus: ${env.copernicus_status}`;
  }

  function renderRecentAlerts(alerts) {
    const container = document.getElementById("recentAlertsList");
    if (!alerts || alerts.length === 0) {
      container.innerHTML = `<div class="alert-row-skeleton">No active alerts recorded.</div>`;
      return;
    }
    container.innerHTML = alerts
      .map((a) => {
        const sevClass = a.severity === "High" ? "" : a.severity === "Medium" ? "medium" : "low";
        return `
        <a class="recent-alert-item" href="/alerts-verification?alert=${a.id}">
          <span class="alert-circle-icon ${sevClass}" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
          </span>
          <div class="recent-alert-body">
            <div class="recent-alert-top">
              <strong>${MangroveApp.escapeHtml(a.title)}</strong>
              <span class="recent-alert-date mono">${MangroveApp.escapeHtml(a.detected_date)}</span>
            </div>
            <div class="recent-alert-sub">${Number(a.area_lost_km2).toFixed(2)} km² &middot; ${MangroveApp.escapeHtml(a.sector)}</div>
          </div>
        </a>`;
      })
      .join("");
  }

  function buildCharts(trendRows, kpis) {
    if (typeof Chart === "undefined") return;
    const trendCtx = document.getElementById("coverageTrendChart");
    if (trendCtx) {
      if (trendChart) trendChart.destroy();
      const trendValueLabelsPlugin = {
        id: "trendValueLabels",
        afterDatasetsDraw(chart) {
          const { ctx } = chart;
          const points = chart.getDatasetMeta(0).data;
          const values = chart.data.datasets[0].data;
          ctx.save();
          ctx.font = '600 11px "IBM Plex Mono", monospace';
          ctx.fillStyle = "#0b4f32";
          ctx.textAlign = "center";
          points.forEach((pt, i) => {
            const val = Number(values[i]).toFixed(1);
            const prev = i > 0 ? Number(values[i - 1]) : null;
            const next = i < values.length - 1 ? Number(values[i + 1]) : null;
            const isDip = prev !== null && next !== null && values[i] < prev && values[i] < next;
            const yOffset = isDip ? 16 : -10;
            ctx.fillText(val, pt.x, pt.y + yOffset);
          });
          ctx.restore();
        },
      };

      trendChart = new Chart(trendCtx, {
        type: "line",
        data: {
          labels: trendRows.map((r) => String(r.year)),
          datasets: [
            {
              label: "Coverage (km²)",
              data: trendRows.map((r) => r.total_coverage_km2),
              borderColor: "#0b4f32",
              backgroundColor: "rgba(11, 79, 50, 0.08)",
              borderWidth: 2.5,
              tension: 0.36,
              pointRadius: 3.8,
              pointHoverRadius: 5.5,
              pointBackgroundColor: "#0b4f32",
              fill: false,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          layout: { padding: { top: 20, right: 18, left: 10 } },
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.parsed.y.toFixed(1)} km²`,
              },
            },
          },
          scales: {
            y: {
              min: 40,
              max: 80,
              grid: { color: "#e6efea" },
              ticks: {
                color: "#6c857b",
                font: { size: 11 },
                callback: (v) => `${v} km²`,
              },
            },
            x: {
              grid: { display: false },
              ticks: { color: "#4e695e", font: { size: 11.5 } },
            },
          },
        },
        plugins: [trendValueLabelsPlugin],
      });
    }

    const donutCtx = document.getElementById("dashSummaryDonut");
    if (donutCtx) {
      if (donutChart) donutChart.destroy();
      donutChart = new Chart(donutCtx, {
        type: "doughnut",
        data: {
          labels: ["Lost Area", "Gained Area", "Stable Area"],
          datasets: [
            {
              data: [kpis.loss_km2, kpis.gain_km2, kpis.stable_km2],
              backgroundColor: ["#ef4444", "#16a34a", "#0284c7"],
              borderWidth: 2.5,
              borderColor: "#ffffff",
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "72%",
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.label}: ${ctx.parsed.toFixed(2)} km²`,
              },
            },
          },
        },
      });
    }
  }

  try {
    const data = await MangroveApp.apiFetch("/api/dashboard");
    MangroveApp.updateNavPendingCount(data.alert_counts.pending);
    renderEnvironment(data.environment);
    renderRecentAlerts(data.recent_alerts);
    buildCharts(data.trend, data.kpis);

    // Initialize Thane Creek Live Map
    const mapPayload = data.map;
    mapInstance = MangroveMap.createBaseMap("liveMangroveMap", mapPayload.center, mapPayload.zoom);
    if (mapInstance) {
      layers.boundary = MangroveMap.renderBoundaries(mapInstance.map, mapPayload.boundaries);
      layers.cells = MangroveMap.renderCells(mapInstance.map, mapPayload.cells, "risk");
      layers.alerts = MangroveMap.renderAlertMarkers(mapInstance.map, mapPayload.alerts);

      const resetView = () => mapInstance.map.setView(mapPayload.center, mapPayload.zoom);
      document.getElementById("dashZoomIn").addEventListener("click", () => mapInstance.map.zoomIn());
      document.getElementById("dashZoomOut").addEventListener("click", () => mapInstance.map.zoomOut());
      document.getElementById("dashResetView").addEventListener("click", resetView);
      document.getElementById("dashRecenterBtn").addEventListener("click", resetView);

      const layersBtn = document.getElementById("dashLayersBtn");
      const layersMenu = document.getElementById("dashLayersMenu");
      layersBtn.addEventListener("click", () => {
        layersMenu.hidden = !layersMenu.hidden;
      });
      layersMenu.querySelectorAll("[data-layer]").forEach((cb) => {
        cb.addEventListener("change", () => {
          const target = layers[cb.getAttribute("data-layer")];
          if (!target) return;
          if (cb.checked) mapInstance.map.addLayer(target);
          else mapInstance.map.removeLayer(target);
        });
      });
      layersMenu.querySelectorAll('input[name="dashBasemap"]').forEach((radio) => {
        radio.addEventListener("change", () => {
          if (radio.value === "street") {
            mapInstance.map.removeLayer(mapInstance.satelliteLayer);
            mapInstance.map.addLayer(mapInstance.streetLayer);
          } else {
            mapInstance.map.removeLayer(mapInstance.streetLayer);
            mapInstance.map.addLayer(mapInstance.satelliteLayer);
          }
        });
      });
    }
  } catch (err) {
    MangroveApp.showToast(`Dashboard failed to load: ${err.message}`, true);
  }

  // Live Open-Meteo / Marine refresh button
  const refreshBtn = document.getElementById("refreshEnvBtn");
  if (refreshBtn) {
    refreshBtn.addEventListener("click", async () => {
      refreshBtn.disabled = true;
      try {
        const res = await MangroveApp.apiFetch("/api/environment/refresh", { method: "POST" });
        renderEnvironment(res.environment);
        MangroveApp.showToast(res.environment.source_note || "Environmental telemetry refreshed.");
      } catch (err) {
        MangroveApp.showToast(`Refresh failed: ${err.message}`, true);
      } finally {
        refreshBtn.disabled = false;
      }
    });
  }
});
