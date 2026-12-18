/* Shared utilities for Smart Mangrove Ecosystem Monitoring */

window.MangroveApp = {
    getMapDefaults() {
        const body = document.body;
        return {
            lat: parseFloat(body.dataset.centerLat || "19.115"),
            lon: parseFloat(body.dataset.centerLon || "72.978"),
            zoom: parseInt(body.dataset.mapZoom || "12", 10),
        };
    },

    createEsriMap(containerId) {
        const def = this.getMapDefaults();
        const map = L.map(containerId, {
            center: [def.lat, def.lon],
            zoom: def.zoom,
            zoomControl: true,
        });

        L.tileLayer(
            "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            {
                attribution: "© Esri",
                maxZoom: 18,
            }
        ).addTo(map);

        return map;
    },

    /**
     * Render vibrant Red / Orange-Yellow / Green heatmap-style risk spots & zones
     * computed strictly from real Sentinel-2 & ESA WorldCover grid scores.
     */
    renderRiskSpotsLayer(targetGroup, gridGeoJson, alertsList = [], options = {}) {
        targetGroup.clearLayers();
        const features = (gridGeoJson && gridGeoJson.features) || [];
        const showAlertPins = options.showAlertPins !== false;
        const fillOpacityBase = options.fillOpacityBase ?? 0.44;

        // Sort features strictly Low -> Medium -> High so red hotspots ALWAYS sit clearly on top
        const rank = { Low: 0, Medium: 1, High: 2 };
        const sortedFeatures = [...features].sort((a, b) => {
            const pa = a.properties || {};
            const pb = b.properties || {};
            const ra = rank[pa.risk_level] ?? 0;
            const rb = rank[pb.risk_level] ?? 0;
            if (ra !== rb) return ra - rb;
            return Number(pa.risk_score || 0) - Number(pb.risk_score || 0);
        });

        // Helper for rich Green -> Lime -> Bright Yellow -> Orange -> Deep Red spectrum
        function riskColor(score, level) {
            if (level === "High" || score >= 52) return "#dc2626";     // Vivid Crimson Red hotspot
            if (score >= 43) return "#f97316";                         // Deep Orange transition
            if (level === "Medium" || score >= 34) return "#facc15";   // Bright Yellow zone
            if (score >= 22) return "#84cc16";                         // Lime-Green moderate
            return "#16a34a";                                          // Rich Green low risk
        }

        const lowFeatures = sortedFeatures.filter((f) => {
            const p = f.properties || {};
            return p.risk_level !== "High" && p.risk_level !== "Medium" && Number(p.risk_score || 0) < 34;
        });
        const medFeatures = sortedFeatures.filter((f) => {
            const p = f.properties || {};
            const s = Number(p.risk_score || 0);
            return p.risk_level !== "High" && s < 52 && (p.risk_level === "Medium" || s >= 34);
        });
        const highFeatures = sortedFeatures.filter((f) => {
            const p = f.properties || {};
            return p.risk_level === "High" || Number(p.risk_score || 0) >= 52;
        });

        const addPopup = (isHigh, isMed) => (f, layer) => {
            const pr = f.properties || {};
            const tagColor = isHigh ? "#b91c1c" : isMed ? "#b45309" : "#15803d";
            layer.bindPopup(
                `<strong style="color:${tagColor};">${this.escapeHtml(pr.risk_level)} Risk Zone</strong> (Score: ${pr.risk_score}/100)<br>` +
                `Mangrove Area: ${pr.area_km2} km²<br>` +
                `Canopy Loss: ${pr.loss_pct}%<br>` +
                `Urban Pressure: ${pr.urban_pressure_pct}%`
            );
        };

        const getCenter = (feat) => {
            const coords = feat.geometry?.coordinates?.[0];
            if (!coords || coords.length < 4) return null;
            return [(coords[0][1] + coords[2][1]) / 2, (coords[0][0] + coords[2][0]) / 2];
        };

        // Tier 1: Low Risk (Green glow + subtle polygon fill)
        lowFeatures.forEach((feat) => {
            const p = feat.properties || {};
            const center = getCenter(feat);
            if (center && Number(p.risk_score || 0) >= 16) {
                L.circle(center, {
                    radius: 400,
                    stroke: false,
                    fillColor: "#22c55e",
                    fillOpacity: 0.16,
                    interactive: false,
                }).addTo(targetGroup);
            }
            L.geoJSON(feat, {
                style: () => ({
                    color: "#15803d",
                    weight: 0.35,
                    opacity: 0.30,
                    fillColor: riskColor(Number(p.risk_score || 0), p.risk_level),
                    fillOpacity: fillOpacityBase * 0.66,
                }),
                onEachFeature: addPopup(false, false),
            }).addTo(targetGroup);
        });

        // Tier 2: Medium Risk (Yellow-Amber glow + polygon fill)
        medFeatures.forEach((feat) => {
            const p = feat.properties || {};
            const center = getCenter(feat);
            if (center) {
                L.circle(center, {
                    radius: 520,
                    stroke: false,
                    fillColor: "#facc15",
                    fillOpacity: 0.32,
                    interactive: false,
                }).addTo(targetGroup);
            }
            L.geoJSON(feat, {
                style: () => ({
                    color: "#b45309",
                    weight: 0.85,
                    opacity: 0.68,
                    fillColor: riskColor(Number(p.risk_score || 0), p.risk_level),
                    fillOpacity: 0.58,
                }),
                onEachFeature: addPopup(false, true),
            }).addTo(targetGroup);
        });

        // Tier 3: High Risk (Vibrant layered orange-red-crimson halo + bold polygon on top of everything)
        highFeatures.forEach((feat) => {
            const center = getCenter(feat);
            if (center) {
                L.circle(center, {
                    radius: 820,
                    stroke: false,
                    fillColor: "#f97316",
                    fillOpacity: 0.24,
                    interactive: false,
                }).addTo(targetGroup);
                L.circle(center, {
                    radius: 560,
                    stroke: false,
                    fillColor: "#ef4444",
                    fillOpacity: 0.48,
                    interactive: false,
                }).addTo(targetGroup);
                L.circle(center, {
                    radius: 320,
                    stroke: false,
                    fillColor: "#dc2626",
                    fillOpacity: 0.66,
                    interactive: false,
                }).addTo(targetGroup);
            }
        });
        highFeatures.forEach((feat) => {
            L.geoJSON(feat, {
                style: () => ({
                    color: "#7f1d1d",
                    weight: 1.9,
                    opacity: 0.96,
                    fillColor: "#dc2626",
                    fillOpacity: 0.80,
                }),
                onEachFeature: addPopup(true, false),
            }).addTo(targetGroup);
        });

        // Layer 3: Crisp interactive sector alert markers (Red / Yellow / Green ringed spots)
        if (showAlertPins && Array.isArray(alertsList)) {
            alertsList.forEach((al) => {
                if (al.latitude == null || al.longitude == null) return;
                const fill =
                    al.severity === "High" ? "#dc2626" : al.severity === "Medium" ? "#f59e0b" : "#16a34a";
                L.circleMarker([al.latitude, al.longitude], {
                    radius: al.severity === "High" ? 10 : 8.5,
                    color: "#ffffff",
                    weight: 2.8,
                    fillColor: fill,
                    fillOpacity: 1,
                })
                    .bindPopup(
                        `<strong>${this.escapeHtml(al.severity)} Alert: ${this.escapeHtml(al.sector_name)}</strong><br>` +
                        `Loss Detected: ${Number(al.area_change_km2 || 0).toFixed(2)} km²<br>` +
                        `Status: ${this.escapeHtml(al.status)}<br>` +
                        `<a href="/alerts?id=${al.id}" style="color:#0b5d3b;font-weight:700;">Inspect Alert →</a>`
                    )
                    .addTo(targetGroup);
            });
        }
    },

    async fetchJson(url, options = {}) {
        const resp = await fetch(url, {
            headers: { "Content-Type": "application/json", ...(options.headers || {}) },
            ...options,
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) {
            throw new Error(data.error || `Request failed (${resp.status})`);
        }
        return data;
    },

    showToast(message) {
        const el = document.getElementById("toast");
        if (!el) return;
        el.textContent = message;
        el.classList.add("show");
        clearTimeout(this._toastTimer);
        this._toastTimer = setTimeout(() => {
            el.classList.remove("show");
        }, 3200);
    },

    escapeHtml(str) {
        return String(str ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    },

    formatDisplayDate(isoDate) {
        if (!isoDate) return "--";
        const d = new Date(isoDate);
        if (Number.isNaN(d.getTime())) return isoDate;
        return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
    },
};
