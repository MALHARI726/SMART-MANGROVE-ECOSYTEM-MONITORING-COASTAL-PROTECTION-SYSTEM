document.addEventListener("DOMContentLoaded", async () => {
  const mapEl = document.getElementById("dashboardMap");
  if (!mapEl) return;

  const map = L.map("dashboardMap", {
    center: [19.115, 72.978],
    zoom: 12,
    zoomControl: false,
  });

  L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { attribution: "&copy; Esri", maxZoom: 18 }
  ).addTo(map);

  document.getElementById("btnRecenterDashboard")?.addEventListener("click", () => {
    map.setView([19.115, 72.978], 12);
  });

  const [boundaries, summary, trendData, alertsData] = await Promise.all([
    fetch("/api/boundaries").then((r) => r.json()).catch(() => null),
    fetch("/api/dashboard/summary").then((r) => r.json()),
    fetch("/api/dashboard/coverage-trend").then((r) => r.json()),
    fetch("/api/dashboard/recent-alerts").then((r) => r.json()),
  ]);

  if (boundaries?.osm_mangroves?.features?.length) {
    L.geoJSON(boundaries.osm_mangroves, {
      style: { color: "#00D6A0", weight: 1.2, fillColor: "#00D6A0", fillOpacity: 0.22 },
    }).addTo(map);
  }
  if (boundaries?.sanctuary?.features?.length) {
    L.geoJSON(boundaries.sanctuary, {
      style: { color: "#00D9FF", weight: 2, dashArray: "6 4", fillOpacity: 0.04 },
    }).addTo(map);
  }

  if (summary.latest_observation) {
    const obs = summary.latest_observation;
    document.getElementById("kpiTotalCoverage").textContent = `${Number(obs.total_area).toFixed(2)} km²`;
    document.getElementById("kpiLatestDate").textContent = `Date: ${obs.observation_date}`;
  }

  if (summary.change_summary) {
    const ch = summary.change_summary;
    const pct = Number(ch.percentage_change || 0);
    document.getElementById("kpiLossArea").textContent = `${Number(ch.loss_area).toFixed(2)} km²`;
    document.getElementById("kpiLossPeriod").textContent = `${ch.earlier_date || ""} to ${ch.later_date || ""}`;
    document.getElementById("kpiGainArea").textContent = `+${Number(ch.gain_area).toFixed(2)} km²`;
    document.getElementById("kpiPctChange").textContent = `Net: ${pct >= 0 ? "+" : ""}${pct}%`;

    const summaryBox = document.getElementById("changeSummaryBox");
    if (summaryBox) {
      summaryBox.innerHTML = `
        <div style="display: flex; flex-direction: column; gap: 12px;">
          <div style="display: flex; align-items: baseline; justify-content: space-between;">
            <span style="font-size: 12px; color: #A9BED4;">Net Change</span>
            <span class="font-mono-tabular ${pct >= 0 ? "text-green" : "text-red"}" style="font-size: 24px; font-weight: 700;">
              ${pct >= 0 ? "+" : ""}${pct.toFixed(1)}%
            </span>
          </div>
          <div class="grid-3" style="font-size: 12px;">
            <div class="sub-tile">
              <div class="text-muted">Loss</div>
              <div class="font-mono-tabular text-red" style="font-weight: 700; margin-top: 2px;">${Number(ch.loss_area).toFixed(1)} km²</div>
            </div>
            <div class="sub-tile">
              <div class="text-muted">Gain</div>
              <div class="font-mono-tabular text-green" style="font-weight: 700; margin-top: 2px;">+${Number(ch.gain_area).toFixed(1)} km²</div>
            </div>
            <div class="sub-tile">
              <div class="text-muted">Stable</div>
              <div class="font-mono-tabular text-teal" style="font-weight: 700; margin-top: 2px;">${Number(ch.stable_area).toFixed(1)} km²</div>
            </div>
          </div>
        </div>
      `;
    }

    if (ch.output_path && summary.bbox) {
      const [minLon, minLat, maxLon, maxLat] = summary.bbox;
      L.imageOverlay(ch.output_path, [[minLat, minLon], [maxLat, maxLon]], { opacity: 0.78 }).addTo(map);
    }
  }

  if (summary.vulnerability_summary) {
    const v = summary.vulnerability_summary;
    const total = Number(v.total_analysed_area || (v.low_risk_area + v.medium_risk_area + v.high_risk_area) || 0);
    document.getElementById("kpiHighRisk").textContent = `${Number(v.high_risk_area).toFixed(2)} km²`;
    document.getElementById("kpiTotalAnalysed").textContent = `Total: ${total.toFixed(2)} km²`;
  }

  if (summary.environmental) {
    const env = summary.environmental;
    document.getElementById("envTemp").textContent = env.temperature_c != null ? `${env.temperature_c} °C` : "-- °C";
    document.getElementById("envSeaLevel").textContent = env.sea_level_msl_m != null ? `${env.sea_level_msl_m} m` : "-- m";
    document.getElementById("envRain").textContent = env.precipitation_mm != null ? `${env.precipitation_mm} mm` : "-- mm";
  }

  const recList = document.getElementById("dashboardRecommendations");
  if (recList && Array.isArray(summary.recommendations) && summary.recommendations.length) {
    recList.innerHTML = summary.recommendations.slice(0, 3).map((r) => `<li>&bull; ${r}</li>`).join("");
  }

  // TrendChart matching TrendChart.tsx
  const canvas = document.getElementById("coverageTrendChart");
  const emptyEl = document.getElementById("trendChartEmpty");
  const trend = trendData.trend || [];
  if (canvas && trend.length) {
    const ctx = canvas.getContext("2d");
    const gradient = ctx.createLinearGradient(0, 0, 0, 210);
    gradient.addColorStop(0, "rgba(34, 216, 117, 0.32)");
    gradient.addColorStop(1, "rgba(0, 217, 255, 0.01)");

    const labels = trend.map((d) => String(d.observation_year));
    const values = trend.map((d) => Number(d.total_area));

    new Chart(ctx, {
      type: "line",
      data: {
        labels,
        datasets: [{
          label: "Mangrove Coverage (km²)",
          data: values,
          borderColor: "#22D875",
          backgroundColor: gradient,
          borderWidth: 2.5,
          fill: true,
          tension: 0.3,
          pointRadius: 5,
          pointHoverRadius: 7,
          pointBackgroundColor: "#22D875",
          pointBorderColor: "#F5F8FF",
          pointBorderWidth: 2,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#071B30",
            borderColor: "rgba(0, 217, 255, 0.35)",
            borderWidth: 1,
            titleColor: "#F5F8FF",
            bodyColor: "#A9BED4",
            padding: 10,
            callbacks: {
              label: (context) => {
                const pt = trend[context.dataIndex];
                return [
                  `Coverage: ${Number(pt.total_area).toFixed(2)} km²`,
                  `Mean NDVI: ${Number(pt.ndvi_mean).toFixed(3)} · NDMI: ${Number(pt.ndmi_mean).toFixed(3)}`,
                  `Observed: ${pt.observation_date}`,
                ];
              },
            },
          },
        },
        scales: {
          x: {
            grid: { color: "rgba(169, 190, 212, 0.08)" },
            ticks: { color: "#A9BED4", font: { family: "JetBrains Mono", size: 11 } },
          },
          y: {
            suggestedMin: Math.max(0, Math.floor(Math.min(...values, 40) - 8)),
            suggestedMax: Math.ceil(Math.max(...values, 65) + 6),
            grid: { color: "rgba(169, 190, 212, 0.08)" },
            ticks: {
              color: "#A9BED4",
              font: { family: "JetBrains Mono", size: 11 },
              callback: (val) => `${val} km²`,
            },
          },
        },
      },
    });
  } else if (canvas && emptyEl) {
    canvas.classList.add("hidden");
    emptyEl.classList.remove("hidden");
  }

  const box = document.getElementById("recentAlertsList");
  const alerts = alertsData.alerts || [];
  if (box && alerts.length) {
    box.innerHTML = alerts.slice(0, 3).map((a) => {
      const sevColor = a.severity === "High" ? "text-red" : a.severity === "Medium" ? "text-yellow" : "text-green";
      return `
        <a href="/alerts-verification" class="sub-panel" style="display: block; padding: 12px; transition: border-color 150ms ease;">
          <div style="display: flex; justify-content: space-between; font-size: 12px;">
            <span class="${sevColor}" style="font-weight: 600;">${a.severity}</span>
            <span class="text-muted font-mono-tabular">${a.status}</span>
          </div>
          <div style="font-size: 14px; font-weight: 600; color: #F5F8FF; margin-top: 2px;" class="truncate">${a.title}</div>
          <div style="font-size: 12px; color: #A9BED4;" class="truncate">${a.location}</div>
        </a>
      `;
    }).join("");
  }
});
