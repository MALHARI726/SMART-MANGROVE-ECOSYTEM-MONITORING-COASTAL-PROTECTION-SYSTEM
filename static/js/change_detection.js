document.addEventListener("DOMContentLoaded", async () => {
    const app = window.MangroveApp;
    const beforeSelect = document.getElementById("cd-before-select");
    const afterSelect = document.getElementById("cd-after-select");
    const analyzeBtn = document.getElementById("btn-analyze-changes");
    const openPlanBtn = document.getElementById("btn-open-restoration-plan");
    const closePlanBtn = document.getElementById("btn-close-restoration-modal");
    const modal = document.getElementById("restoration-modal");

    let trendChartInstance = null;

    const trendLabelsPlugin = {
        id: "trendLabelsPlugin",
        afterDatasetsDraw(chart) {
            const { ctx } = chart;
            const ds = chart.data.datasets[0];
            const meta = chart.getDatasetMeta(0);
            if (!meta || !ds) return;
            ctx.save();
            ctx.font = "700 10.5px 'JetBrains Mono', 'Plus Jakarta Sans', sans-serif";
            ctx.fillStyle = "#0a2e22";
            ctx.textAlign = "center";
            ctx.textBaseline = "bottom";
            meta.data.forEach((pt, idx) => {
                const v = ds.data[idx];
                if (v == null) return;
                ctx.fillText(`${Number(v).toFixed(1)} km²`, pt.x, pt.y - 8);
            });
            ctx.restore();
        },
    };

    function renderTrendChart(series) {
        const ctx = document.getElementById("cd-trend-chart")?.getContext("2d");
        if (!ctx || !series || !series.length) return;
        if (trendChartInstance) trendChartInstance.destroy();

        const grad = ctx.createLinearGradient(0, 0, 0, 175);
        grad.addColorStop(0, "rgba(22, 163, 74, 0.28)");
        grad.addColorStop(1, "rgba(22, 163, 74, 0.03)");

        trendChartInstance = new Chart(ctx, {
            type: "line",
            data: {
                labels: series.map((r) => String(r.year)),
                datasets: [
                    {
                        label: "Area (km²)",
                        data: series.map((r) => r.total_coverage_km2),
                        borderColor: "#16a34a",
                        backgroundColor: grad,
                        borderWidth: 2.5,
                        tension: 0.3,
                        fill: true,
                        pointBackgroundColor: "#16a34a",
                        pointBorderColor: "#ffffff",
                        pointBorderWidth: 2,
                        pointRadius: 5,
                    },
                ],
            },
            plugins: [trendLabelsPlugin],
            options: {
                responsive: true,
                maintainAspectRatio: false,
                layout: { padding: { top: 22, right: 16, left: 10 } },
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
                        ticks: { color: "#3e5e50", font: { size: 11, weight: "600" } },
                    },
                    y: {
                        suggestedMin: 40,
                        grid: { color: "rgba(10, 46, 34, 0.07)" },
                        ticks: {
                            color: "#3e5e50",
                            font: { size: 10.5 },
                            callback: (v) => `${v}`,
                        },
                    },
                },
            },
        });
    }

    function renderRestorationPlan(plan) {
        const tbody = document.getElementById("restoration-plan-tbody");
        if (!tbody) return;
        if (!plan || !plan.length) {
            tbody.innerHTML = `<tr><td colspan="5" class="text-muted">No sector data available.</td></tr>`;
            return;
        }
        tbody.innerHTML = plan
            .map((row) => {
                const badgeCls =
                    row.priority === "High" ? "badge-high" : row.priority === "Medium" ? "badge-medium" : "badge-low";
                return `
                <tr>
                    <td style="font-weight:600;">${app.escapeHtml(row.short_name || row.sector_name)}</td>
                    <td class="tabular-nums text-red" style="font-weight:700;">-${Number(row.loss_km2 || 0).toFixed(2)} km²</td>
                    <td class="tabular-nums text-green" style="font-weight:700;">+${Number(row.gain_km2 || 0).toFixed(2)} km²</td>
                    <td><span class="badge ${badgeCls}">${app.escapeHtml(row.priority)}</span></td>
                    <td class="text-muted">${app.escapeHtml(row.action)}</td>
                </tr>`;
            })
            .join("");
    }

    function renderComparison(data) {
        const bYear = data.before_date?.slice(0, 4) || "--";
        const aYear = data.after_date?.slice(0, 4) || "--";

        document.getElementById("cd-before-title").textContent = `Satellite Image – ${bYear}`;
        document.getElementById("cd-before-date-label").textContent = data.before_date || "--";
        document.getElementById("cd-before-img").src = data.before_image_path || "";

        document.getElementById("cd-after-title").textContent = `Satellite Image – ${aYear}`;
        document.getElementById("cd-after-date-label").textContent = data.after_date || "--";
        document.getElementById("cd-after-img").src = data.after_image_path || "";

        const pct = Number(data.net_change_pct || 0);
        const sign = pct >= 0 ? "+" : "";
        const netEl = document.getElementById("cd-net-pct");
        netEl.textContent = `${sign}${pct.toFixed(1)}%`;
        netEl.className = `tabular-nums ${pct >= 0 ? "text-green" : "text-red"}`;

        const arrowEl = document.getElementById("cd-trend-arrow");
        if (arrowEl) {
            arrowEl.textContent = pct >= 0 ? "↑" : "↓";
            arrowEl.style.color = pct >= 0 ? "var(--emerald-bright)" : "var(--red)";
        }

        document.getElementById("cd-loss-val").textContent = `-${Number(data.loss_km2 || 0).toFixed(2)} km²`;
        document.getElementById("cd-gain-val").textContent = `+${Number(data.gain_km2 || 0).toFixed(2)} km²`;
        document.getElementById("cd-stable-val").textContent = `${Number(data.stable_km2 || 0).toFixed(2)} km²`;

        const insightsEl = document.getElementById("cd-insights-list");
        insightsEl.innerHTML = (data.insights || [])
            .map((line) => `<li>${app.escapeHtml(line)}</li>`)
            .join("");

        renderTrendChart(data.trend_series || []);
        renderRestorationPlan(data.restoration_plan || []);
    }

    openPlanBtn?.addEventListener("click", () => {
        if (modal) modal.hidden = false;
    });
    closePlanBtn?.addEventListener("click", () => {
        if (modal) modal.hidden = true;
    });
    modal?.addEventListener("click", (e) => {
        if (e.target === modal) modal.hidden = true;
    });

    try {
        const [obsData, latestCd] = await Promise.all([
            app.fetchJson("/api/observations"),
            app.fetchJson("/api/change-detection"),
        ]);

        const observations = obsData.observations || [];
        const optionsHtml = observations
            .map((o) => `<option value="${o.observation_date}">${o.observation_date} (${o.year})</option>`)
            .join("");

        beforeSelect.innerHTML = optionsHtml;
        afterSelect.innerHTML = optionsHtml;

        if (latestCd) {
            beforeSelect.value = latestCd.before_date;
            afterSelect.value = latestCd.after_date;
            renderComparison(latestCd);
        }
    } catch (err) {
        app.showToast(err.message);
    }

    analyzeBtn?.addEventListener("click", async () => {
        const beforeDate = beforeSelect.value;
        const afterDate = afterSelect.value;
        if (!beforeDate || !afterDate || beforeDate === afterDate) {
            app.showToast("Please select two distinct observation dates.");
            return;
        }

        analyzeBtn.disabled = true;
        const origHtml = analyzeBtn.innerHTML;
        analyzeBtn.textContent = "Processing Sentinel-2...";
        try {
            const result = await app.fetchJson("/api/change-detection/analyze", {
                method: "POST",
                body: JSON.stringify({ before_date: beforeDate, after_date: afterDate }),
            });
            renderComparison(result);
            app.showToast(`Change detection complete (${result.before_date} → ${result.after_date}).`);
        } catch (err) {
            app.showToast(err.message);
        } finally {
            analyzeBtn.disabled = false;
            analyzeBtn.innerHTML = origHtml;
        }
    });
});
