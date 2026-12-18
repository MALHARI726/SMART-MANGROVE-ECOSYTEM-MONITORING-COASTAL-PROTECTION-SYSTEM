/* Shared Leaflet map renderer for Thane Creek satellite monitoring layers */

window.MangroveMap = (function () {
  const ESRI_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
  const OSM_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";

  function riskColor(level) {
    if (level === "high") return "#ef4444";
    if (level === "medium") return "#f59e0b";
    return "#16a34a";
  }

  function changeColor(status, mode) {
    if (mode === "before") return "#0f9f82";
    if (status === "loss") return "#ef4444";
    if (status === "gain") return "#16a34a";
    return "#0f9f82";
  }

  function createBaseMap(elementId, center, zoom, opts = {}) {
    const el = document.getElementById(elementId);
    if (!el || typeof L === "undefined") return null;

    const map = L.map(elementId, {
      center: center || [19.115, 72.974],
      zoom: zoom || 12,
      zoomControl: false,
      attributionControl: true,
      scrollWheelZoom: opts.scrollWheelZoom !== false,
    });

    const satelliteLayer = L.tileLayer(ESRI_URL, {
      attribution: "Tiles &copy; Esri",
      maxZoom: 18,
    }).addTo(map);

    const streetLayer = L.tileLayer(OSM_URL, {
      attribution: "&copy; OpenStreetMap",
      maxZoom: 18,
    });

    return { map, satelliteLayer, streetLayer };
  }

  function renderBoundaries(map, boundaries) {
    const group = L.layerGroup().addTo(map);
    (boundaries || []).forEach((b) => {
      const isSecondary = b.style === "secondary";
      L.polygon(b.coordinates, {
        color: isSecondary ? "#a7f3d0" : "#ffffff",
        weight: isSecondary ? 1.6 : 2.3,
        dashArray: isSecondary ? "4 5" : "7 6",
        opacity: isSecondary ? 0.85 : 0.95,
        fillColor: "#0b4f32",
        fillOpacity: isSecondary ? 0.05 : 0.02,
      })
        .bindTooltip(b.name, { sticky: true })
        .addTo(group);
    });
    return group;
  }

  function renderCells(map, cells, mode = "risk", filterLevel = "all") {
    const group = L.layerGroup().addTo(map);
    (cells || []).forEach((cell) => {
      if (mode === "risk" && filterLevel !== "all" && cell.risk_level !== filterLevel) {
        return;
      }
      const color =
        mode === "risk"
          ? riskColor(cell.risk_level)
          : changeColor(cell.change_status, mode);

      const radius = mode === "mini-before" || mode === "mini-after" ? 190 : 230;
      const circle = L.circle([cell.lat, cell.lng], {
        radius,
        color: color,
        weight: 0.5,
        fillColor: color,
        fillOpacity: mode === "before" ? 0.56 : 0.78,
      });

      if (cell.sector_name) {
        const scoreLabel =
          cell.vulnerability_score != null ? `${cell.vulnerability_score} / 100` : "Insufficient Data";
        const moistureLabel =
          cell.moisture_stress != null ? cell.moisture_stress.toFixed(2) : "Missing (excluded)";
        circle.bindPopup(
          `<div style="font-size:12.5px;line-height:1.45;min-width:190px">
            <strong style="color:#0b4f32">${MangroveApp.escapeHtml(cell.sector_name)}</strong><br/>
            <span>${MangroveApp.escapeHtml(cell.sub_zone || "")}</span><hr style="margin:5px 0;border:none;border-top:1px solid #e2ece6"/>
            <div><strong>Risk:</strong> ${MangroveApp.escapeHtml(String(cell.risk_level || "").toUpperCase())} (${scoreLabel})</div>
            <div><strong>Status:</strong> ${MangroveApp.escapeHtml(cell.change_status || "")}</div>
            <div><strong>NDVI:</strong> ${cell.ndvi_2023 ?? "N/A"} &rarr; ${cell.ndvi_2026 ?? "N/A"}</div>
            <div><strong>Moisture Stress:</strong> ${moistureLabel}</div>
            <div style="color:#6c857b;margin-top:4px;font-size:11px">${MangroveApp.escapeHtml(cell.source_name || "")} (${MangroveApp.escapeHtml(cell.observation_date || "")})</div>
          </div>`
        );
      }

      circle.addTo(group);
    });
    return group;
  }

  function renderAlertMarkers(map, alerts) {
    const group = L.layerGroup().addTo(map);
    (alerts || []).forEach((a) => {
      const col = a.severity === "High" ? "#ef4444" : a.severity === "Medium" ? "#f59e0b" : "#16a34a";
      L.circleMarker([a.lat, a.lng], {
        radius: 8,
        color: "#ffffff",
        weight: 2.5,
        fillColor: col,
        fillOpacity: 1,
      })
        .bindPopup(
          `<div style="font-size:12.5px;line-height:1.45">
            <strong style="color:#0b4f32">${MangroveApp.escapeHtml(a.title)}</strong><br/>
            ${MangroveApp.escapeHtml(a.sector)} — ${MangroveApp.escapeHtml(a.location_detail)}<br/>
            <strong>Severity:</strong> ${MangroveApp.escapeHtml(a.severity)} &middot; <strong>Status:</strong> ${MangroveApp.escapeHtml(a.status)}<br/>
            <a href="/alerts-verification?alert=${a.id}" style="color:#1d63dc;font-weight:600">Inspect Alert &rarr;</a>
          </div>`
        )
        .addTo(group);
    });
    return group;
  }

  function syncMaps(mapA, mapB) {
    let syncing = false;
    function sync(src, dst) {
      src.on("move", () => {
        if (syncing) return;
        syncing = true;
        dst.setView(src.getCenter(), src.getZoom(), { animate: false });
        syncing = false;
      });
    }
    sync(mapA, mapB);
    sync(mapB, mapA);
  }

  return { createBaseMap, renderBoundaries, renderCells, renderAlertMarkers, syncMaps };
})();
