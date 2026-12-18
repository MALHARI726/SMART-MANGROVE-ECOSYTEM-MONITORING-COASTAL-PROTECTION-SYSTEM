window.MangroveMapHelper = {
  createMap(elementId, studyArea) {
    const map = L.map(elementId).setView([studyArea.centerLat, studyArea.centerLng], studyArea.zoom || 12);
    const sat = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      { attribution: "Imagery © Esri", maxZoom: 18 }
    );
    const osm = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap contributors",
      maxZoom: 18,
    });
    sat.addTo(map);
    L.control.layers({ "Satellite Imagery": sat, "Street Map": osm }).addTo(map);
    const overlayGroup = L.layerGroup().addTo(map);
    return { map, overlayGroup };
  },

  renderStudyLayers(overlayGroup, studyArea, options = {}) {
    overlayGroup.clearLayers();

    if (studyArea.boundaryGeoJson) {
      L.geoJSON(studyArea.boundaryGeoJson, {
        style: { color: "#e2e8f0", weight: 2, dashArray: "6 6", fillOpacity: 0.04 },
      })
        .bindPopup(`<strong>${studyArea.name}</strong><br/>Study Boundary · ${studyArea.baselineAreaHa} ha`)
        .addTo(overlayGroup);
    }

    if (options.showBaseline !== false && studyArea.mangroveBaselineGeoJson) {
      L.geoJSON(studyArea.mangroveBaselineGeoJson, {
        style: {
          color: "#16a34a",
          weight: 2,
          fillColor: "#16a34a",
          fillOpacity: options.baselineOpacity ?? 0.35,
        },
        onEachFeature(feature, layer) {
          const p = feature.properties || {};
          layer.bindPopup(`<strong>${p.name || "Mangrove Area"}</strong><br/>Sector: ${p.sector || "—"} · ${p.area_ha || "—"} ha`);
        },
      }).addTo(overlayGroup);
    }

    if (options.vulnerabilityZones) {
      options.vulnerabilityZones.forEach((zone) => {
        const color =
          zone.category === "High" ? "#dc2626" : zone.category === "Medium" ? "#d97706" : zone.category === "Low" ? "#16a34a" : "#64748b";
        const poly = L.geoJSON(zone.geometryGeoJson, {
          style: { color, weight: 2, fillColor: color, fillOpacity: 0.38 },
        });
        poly.bindPopup(`<strong>${zone.zoneName}</strong><br/>Score: ${zone.score ?? "Not Enough Data"}/100 (${zone.category})<br/>Coverage: ${zone.dataCompletenessPct}%`);
        poly.on("click", () => options.onSelectZone?.(zone));
        poly.addTo(overlayGroup);

        const mk = L.circleMarker([zone.latitude, zone.longitude], {
          radius: zone.category === "High" ? 8 : 6,
          color: "#ffffff",
          weight: 2,
          fillColor: color,
          fillOpacity: 0.95,
        });
        mk.on("click", () => options.onSelectZone?.(zone));
        mk.addTo(overlayGroup);
      });
    }
  },
};
