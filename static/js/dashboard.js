document.addEventListener("DOMContentLoaded", async () => {
    const app = window.MangroveApp;
    const map = app.createEsriMap("dashboard-map");
    const defaults = app.getMapDefaults();

    const layerGroups = {
        boundary: L.layerGroup().addTo(map),
        extent: L.layerGroup().addTo(map),
        change: L.layerGroup().addTo(map),
        risk: L.layerGroup().addTo(map),
    };

    const btnBefore = document.getElementById("btn-map-before");
    const btnAfter = document.getElementById("btn-map-after");
    const btnChange = document.getElementById("btn-map-change");

    document.getElementById("btn-recenter-dashboard")?.addEventListener("click", () => {
        map.setView([defaults.lat, defaults.lon], defaults.zoom);
    });

    function renderSparklineSvg(containerId, values, colorHex) {
        const el = document.getElementById(containerId);
        if (!el || !values || values.length < 2) return;
        const w = 108;
        const h = 38;
        const pad = 4;
        const min = Math.min(...values);
        const max = Math.max(...values);
        const span = max - min || 1;
        const pts = values.map((v, i) => {
            const x = pad + (i / (values.length - 1)) * (w - pad * 2);
            const y = h - pad - ((v - min) / span) * (h - pad * 2);
            return [x, y];
        });
        const linePath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
        const areaPath = `${linePath} L${(w - pad).toFixed(1)},${h} L${pad},${h} Z`;
        const gradId = `spark-grad-${containerId}`;
        el.innerHTML = `
            <svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" preserveAspectRatio="none">
                <defs>
                    <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stop-color="${colorHex}" stop-opacity="0.32"/>
                        <stop offset="100%" stop-color="${colorHex}" stop-opacity="0.02"/>
                    </linearGradient>
                </defs>
                <path d="${areaPath}" fill="url(#${gradId})"/>
                <path d="${linePath}" fill="none" stroke="${colorHex}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>`;
    }

    async function loadGeoLayer(urlPath, group, styleFn, onEachFn) {
        try {
            const gj = await app.fetchJson(urlPath);
            group.clearLayers();
            L.geoJSON(gj, {
                style: styleFn,
                onEachFeature: onEachFn,
            }).addTo(group);
        } catch (err) {
            console.warn(`Layer ${urlPath} unavailable:`, err);
        }
    }

    const extentStyle = () => ({
        color: "#16a34a",
        weight: 0.5,
        opacity: 0.35,
        fillColor: "#16a34a",
        fillOpacity: 0.32,
    });

    const changeStyle = (feat) => {
        const isLoss = feat.properties?.change_type === "loss";
        return {
            color: isLoss ? "#b91c1c" : "#16a34a",
            weight: 1.1,
            opacity: 0.9,
            fillColor: isLoss ? "#ef4444" : "#22c55e",
            fillOpacity: 0.68,
        };
    };

    const changePopup = (feat, layer) => {
        const t = feat.properties?.change_type === "loss" ? "Mangrove Loss" : "Mangrove Gain";
        layer.bindPopup(`<strong>${t}</strong>`);
    };

    // Load core map data
    const [, , , vulnGridGj, alertsResp] = await Promise.all([
        loadGeoLayer("/api/geojson/boundary", layerGroups.boundary, () => ({
            color: "#ffffff",
            weight: 2,
            dashArray: "6 5",
            fillOpacity: 0.04,
            fillColor: "#16a34a",
        })),
        loadGeoLayer("/api/geojson/extent", layerGroups.extent, extentStyle),
        loadGeoLayer("/api/geojson/change", layerGroups.change, changeStyle, changePopup),
        app.fetchJson("/api/geojson/vulnerability").catch(() => ({ type: "FeatureCollection", features: [] })),
        app.fetchJson("/api/alerts").catch(() => ({ alerts: [] })),
    ]);

    app.renderRiskSpotsLayer(layerGroups.risk, vulnGridGj, alertsResp.alerts || [], {
        showAlertPins: true,
        fillOpacityBase: 0.38,
    });

    setTimeout(() => map.invalidateSize(), 120);

    function bindLayerToggle(checkboxId, group) {
        const cb = document.getElementById(checkboxId);
        if (!cb) return;
        cb.addEventListener("change", () => {
            if (cb.checked) map.addLayer(group);
            else map.removeLayer(group);
        });
    }

    bindLayerToggle("layer-boundary", layerGroups.boundary);
    bindLayerToggle("layer-extent", layerGroups.extent);
    bindLayerToggle("layer-change", layerGroups.change);
    bindLayerToggle("layer-risk", layerGroups.risk);

    function setActiveMapBtn(activeBtn) {
        [btnBefore, btnAfter, btnChange].forEach((b) => b?.classList.remove("active"));
        activeBtn?.classList.add("active");
    }

    // Inline Chart.js value label plugin for crisp labels above trend points
    const valueLabelsPlugin = {
        id: "valueLabelsPlugin",
        afterDatasetsDraw(chart) {
            const { ctx } = chart;
            const ds = chart.data.datasets[0];
            const meta = chart.getDatasetMeta(0);
            if (!meta || !ds) return;
            ctx.save();
            ctx.font = "700 11px 'JetBrains Mono', 'Plus Jakarta Sans', sans-serif";
            ctx.fillStyle = "#0a2e22";
            ctx.textAlign = "center";
            ctx.textBaseline = "bottom";
            meta.data.forEach((pt, idx) => {
                const v = ds.data[idx];
                if (v == null) return;
                ctx.fillText(`${Number(v).toFixed(1)}`, pt.x, pt.y - 10);
            });
            ctx.restore();
        },
    };

    try {
        const data = await app.fetchJson("/api/dashboard");
        const kpis = data.kpis || {};
        const cd = data.change_summary || {};
        const cond = data.coastal_conditions || {};
        const ts = data.coverage_timeseries || [];

        // Bind year/change segmented toggle buttons using REAL observation dates
        if (kpis.before_year && btnBefore) btnBefore.textContent = kpis.before_year;
        if (kpis.after_year && btnAfter) btnAfter.textContent = kpis.after_year;

        const cbExtent = document.getElementById("layer-extent");
        const cbChange = document.getElementById("layer-change");
        const cbRisk = document.getElementById("layer-risk");

        btnBefore?.addEventListener("click", async () => {
            setActiveMapBtn(btnBefore);
            if (kpis.before_date) {
                await loadGeoLayer(`/api/geojson/extent?date=${encodeURIComponent(kpis.before_date)}`, layerGroups.extent, extentStyle);
            }
            map.addLayer(layerGroups.extent);
            map.removeLayer(layerGroups.change);
            map.removeLayer(layerGroups.risk);
            if (cbExtent) cbExtent.checked = true;
            if (cbChange) cbChange.checked = false;
            if (cbRisk) cbRisk.checked = false;
        });

        btnAfter?.addEventListener("click", async () => {
            setActiveMapBtn(btnAfter);
            if (kpis.after_date) {
                await loadGeoLayer(`/api/geojson/extent?date=${encodeURIComponent(kpis.after_date)}`, layerGroups.extent, extentStyle);
            }
            map.addLayer(layerGroups.extent);
            map.removeLayer(layerGroups.change);
            map.removeLayer(layerGroups.risk);
            if (cbExtent) cbExtent.checked = true;
            if (cbChange) cbChange.checked = false;
            if (cbRisk) cbRisk.checked = false;
        });

        btnChange?.addEventListener("click", async () => {
            setActiveMapBtn(btnChange);
            if (kpis.after_date) {
                await loadGeoLayer(`/api/geojson/extent?date=${encodeURIComponent(kpis.after_date)}`, layerGroups.extent, extentStyle);
            }
            map.addLayer(layerGroups.extent);
            map.addLayer(layerGroups.change);
            map.addLayer(layerGroups.risk);
            if (cbExtent) cbExtent.checked = true;
            if (cbChange) cbChange.checked = true;
            if (cbRisk) cbRisk.checked = true;
        });

        // KPI 1: Total Coverage + YoY delta + real timeseries sparkline
        document.getElementById("kpi-total-coverage").textContent =
            kpis.total_coverage_km2 != null ? `${kpis.total_coverage_km2.toFixed(1)} km²` : "Data Unavailable";
        const yoyEl = document.getElementById("kpi-total-delta");
        if (kpis.coverage_yoy_pct != null) {
            const sign = kpis.coverage_yoy_pct >= 0 ? "▲ +" : "▼ ";
            yoyEl.textContent = `${sign}${kpis.coverage_yoy_pct.toFixed(1)}% vs prev year`;
            yoyEl.className = `kpi-delta tabular-nums ${kpis.coverage_yoy_pct >= 0 ? "text-green" : "text-red"}`;
        } else {
            yoyEl.textContent = `Date: ${kpis.latest_date || "--"}`;
        }
        renderSparklineSvg("spark-coverage", ts.map((r) => r.total_coverage_km2), "#16a34a");

        // KPI 2: Mangrove Loss + real sector loss sparkline
        const sectorStats = cd.sector_stats || [];
        document.getElementById("kpi-loss").textContent =
            kpis.loss_km2 != null ? `${kpis.loss_km2.toFixed(2)} km²` : "Data Unavailable";
        document.getElementById("kpi-period").textContent =
            kpis.before_year && kpis.after_year ? `${kpis.before_year}–${kpis.after_year} period` : "--";
        if (sectorStats.length >= 2) {
            renderSparklineSvg("spark-loss", sectorStats.map((s) => Number(s.loss_km2 || 0)), "#dc2626");
        }

        // KPI 3: Mangrove Gain + real sector gain sparkline
        document.getElementById("kpi-gain").textContent =
            kpis.gain_km2 != null ? `+${kpis.gain_km2.toFixed(2)} km²` : "Data Unavailable";
        const netSign = (kpis.net_change_pct ?? 0) >= 0 ? "+" : "";
        document.getElementById("kpi-net-pct").textContent =
            kpis.net_change_pct != null ? `▲ Net: ${netSign}${kpis.net_change_pct.toFixed(1)}%` : "Net: --";
        if (sectorStats.length >= 2) {
            renderSparklineSvg("spark-gain", sectorStats.map((s) => Number(s.gain_km2 || 0)), "#16a34a");
        }

        // KPI 4: Coastal Protection % + circular ring gauge
        const protPct = kpis.coastal_protection_pct;
        document.getElementById("kpi-protection").textContent =
            protPct != null ? `${protPct.toFixed(1)}%` : "Data Unavailable";
        document.getElementById("kpi-vuln-total").textContent =
            kpis.total_monitored_km2 != null ? `${kpis.total_monitored_km2.toFixed(1)} km² monitored` : "Area Covered";
        const ringEl = document.getElementById("kpi-protection-ring");
        if (ringEl && protPct != null) {
            const circumference = 2 * Math.PI * 19;
            ringEl.setAttribute("stroke-dashoffset", String(circumference * (1 - protPct / 100)));
        }

        // Coastal Conditions strip
        document.getElementById("cond-temp").textContent =
            cond.temperature_c != null ? `${Number(cond.temperature_c).toFixed(1)} °C` : "N/A";
        document.getElementById("cond-sea").textContent =
            cond.sea_level_m != null ? `${Number(cond.sea_level_m).toFixed(2)} m` : "N/A";
        document.getElementById("cond-rain").textContent =
            cond.rain_mm != null ? `${Number(cond.rain_mm).toFixed(0)} mm` : "N/A";

        const availNames = (data.datasets || [])
            .map((d) => `${d.name.split(" ")[0]}: ${d.status === "Available" ? "Live" : "Unavailable"}`)
            .slice(0, 4)
            .join(" · ");
        document.getElementById("dataset-availability-line").textContent = availNames || "Real satellite datasets active";

        // Coverage Trend Area Chart with value labels above points
        const ctx = document.getElementById("coverage-chart")?.getContext("2d");
        if (ctx && ts.length) {
            const grad = ctx.createLinearGradient(0, 0, 0, 290);
            grad.addColorStop(0, "rgba(22, 163, 74, 0.28)");
            grad.addColorStop(1, "rgba(22, 163, 74, 0.02)");

            new Chart(ctx, {
                type: "line",
                data: {
                    labels: ts.map((r) => String(r.year)),
                    datasets: [
                        {
                            label: "Mangrove Coverage (km²)",
                            data: ts.map((r) => r.total_coverage_km2),
                            borderColor: "#0b5d3b",
                            backgroundColor: grad,
                            borderWidth: 2.8,
                            tension: 0.36,
                            fill: true,
                            pointBackgroundColor: "#16a34a",
                            pointBorderColor: "#ffffff",
                            pointBorderWidth: 2.2,
                            pointRadius: 5.5,
                            pointHoverRadius: 7.5,
                        },
                    ],
                },
                plugins: [valueLabelsPlugin],
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    layout: { padding: { top: 24, right: 12, left: 6 } },
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            callbacks: {
                                label: (item) => `${item.parsed.y.toFixed(2)} km²`,
                            },
                        },
                    },
                    scales: {
                        x: {
                            grid: { color: "rgba(10, 46, 34, 0.06)" },
                            ticks: { color: "#3e5e50", font: { size: 11.5, weight: "600" } },
                        },
                        y: {
                            suggestedMin: 40,
                            suggestedMax: 78,
                            grid: { color: "rgba(10, 46, 34, 0.07)" },
                            ticks: {
                                color: "#3e5e50",
                                font: { size: 11, weight: "500" },
                                callback: (v) => `${v} km²`,
                            },
                        },
                    },
                },
            });
        }

        // Bottom Change Summary Donut Chart
        if (cd.net_change_pct != null) {
            const sign = cd.net_change_pct >= 0 ? "+" : "";
            const netEl = document.getElementById("summary-net-pct");
            netEl.textContent = `Net ${sign}${cd.net_change_pct.toFixed(1)}%`;
            netEl.className = `tabular-nums ${cd.net_change_pct >= 0 ? "text-green" : "text-red"}`;
        }
        document.getElementById("donut-total-km2").textContent =
            kpis.total_coverage_km2 != null ? `${kpis.total_coverage_km2.toFixed(1)}` : "--";
        document.getElementById("summary-loss").textContent =
            cd.loss_km2 != null ? `${cd.loss_km2.toFixed(2)} km² (${kpis.loss_share_pct ?? 0}%)` : "--";
        document.getElementById("summary-gain").textContent =
            cd.gain_km2 != null ? `${cd.gain_km2.toFixed(2)} km² (${kpis.gain_share_pct ?? 0}%)` : "--";
        document.getElementById("summary-stable").textContent =
            cd.stable_km2 != null ? `${cd.stable_km2.toFixed(2)} km² (${kpis.stable_share_pct ?? 0}%)` : "--";

        const donutCtx = document.getElementById("change-donut-chart")?.getContext("2d");
        if (donutCtx && cd.loss_km2 != null) {
            new Chart(donutCtx, {
                type: "doughnut",
                data: {
                    labels: ["Lost Area", "Gained Area", "Stable Area"],
                    datasets: [
                        {
                            data: [cd.loss_km2, cd.gain_km2, cd.stable_km2],
                            backgroundColor: ["#ef4444", "#22c55e", "#0284c7"],
                            borderColor: "#ffffff",
                            borderWidth: 3,
                        },
                    ],
                },
                options: {
                    cutout: "70%",
                    responsive: true,
                    maintainAspectRatio: true,
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            callbacks: {
                                label: (item) => `${item.label}: ${Number(item.parsed).toFixed(2)} km²`,
                            },
                        },
                    },
                },
            });
        }

        // Recent Alerts with severity icon badges
        const alertsBox = document.getElementById("recent-alerts-container");
        const recent = data.recent_alerts || [];
        if (alertsBox) {
            if (!recent.length) {
                alertsBox.innerHTML = `<div class="inner-box text-muted">No recent alerts detected.</div>`;
            } else {
                const iconFor = (sev) => {
                    if (sev === "High") {
                        return `<span class="alert-mini-icon icon-high"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg></span>`;
                    }
                    if (sev === "Medium") {
                        return `<span class="alert-mini-icon icon-med"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg></span>`;
                    }
                    return `<span class="alert-mini-icon icon-low"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg></span>`;
                };

                alertsBox.innerHTML = recent
                    .map((al) => {
                        const sevColor =
                            al.severity === "High" ? "text-red" : al.severity === "Medium" ? "text-amber" : "text-green";
                        return `
                        <a href="/alerts?id=${al.id}" class="recent-alert-row">
                            ${iconFor(al.severity)}
                            <div style="flex:1; min-width:0;">
                                <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
                                    <span class="${sevColor}" style="font-size:13px; font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${app.escapeHtml(al.title)}</span>
                                    <span class="text-muted tabular-nums" style="font-size:11px; flex-shrink:0;">${app.escapeHtml(al.detection_date || "")}</span>
                                </div>
                                <div class="text-muted" style="font-size:11.5px; margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                                    ${Number(al.area_change_km2 || 0).toFixed(2)} km² · ${app.escapeHtml(al.sector_name || al.location)}
                                </div>
                            </div>
                        </a>`;
                    })
                    .join("");
            }
        }

        // Checkmark Recommendations list
        const recEl = document.getElementById("recommendations-list");
        if (recEl) {
            const recs = data.recommendations || [];
            recEl.innerHTML = recs
                .map(
                    (r) => `
                    <li>
                        <span class="check-badge" aria-hidden="true">✓</span>
                        <span>${app.escapeHtml(r)}</span>
                    </li>`
                )
                .join("");
        }
    } catch (err) {
        app.showToast(err.message);
    }
});
