window.MangroveCharts = {
  instances: {},

  renderTrendChart(canvasId, history) {
    const ctx = document.getElementById(canvasId);
    if (!ctx) return;
    if (this.instances[canvasId]) this.instances[canvasId].destroy();

    this.instances[canvasId] = new Chart(ctx, {
      type: "line",
      data: {
        labels: history.map((h) => h.year),
        datasets: [
          {
            label: "Current Coverage %",
            data: history.map((h) => h.coveragePct),
            borderColor: "#166534",
            backgroundColor: "rgba(22,101,52,0.1)",
            fill: true,
            tension: 0.25,
          },
          {
            label: "Historical Average %",
            data: history.map((h) => h.historicalPct),
            borderColor: "#94a3b8",
            borderDash: [5, 5],
            tension: 0.25,
          },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false, scales: { y: { min: 0, max: 100 } } },
    });
  },

  renderVulnDoughnut(canvasId, dist) {
    const ctx = document.getElementById(canvasId);
    if (!ctx) return;
    if (this.instances[canvasId]) this.instances[canvasId].destroy();

    this.instances[canvasId] = new Chart(ctx, {
      type: "doughnut",
      data: {
        labels: ["Low (0-33)", "Medium (34-66)", "High (67-100)"],
        datasets: [
          {
            data: [dist.low, dist.medium, dist.high],
            backgroundColor: ["#16a34a", "#d97706", "#dc2626"],
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          title: { display: false },
        },
      },
    });
  },
};
