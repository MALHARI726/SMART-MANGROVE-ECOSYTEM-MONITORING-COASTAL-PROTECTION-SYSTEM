import json
import sqlite3
from modules.vulnerability import compute_vulnerability_score
from satellite.demo_change_detection import generate_demo_change_detection_run


def seed_study_areas(conn: sqlite3.Connection) -> None:
    now = "2025-04-25T14:30:00Z"
    area = {
        "id": "thane-creek",
        "name": "Thane Creek",
        "region": "Maharashtra",
        "country": "India",
        "center_lat": 19.115,
        "center_lng": 72.985,
        "zoom": 12,
        "bbox": [72.92, 19.01, 73.05, 19.22],
        "baseline_area_ha": 12450.0,
        "boundary": {
            "type": "Feature",
            "properties": {"name": "Thane Creek Study Boundary", "type": "Study Area"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [72.935, 19.215], [73.025, 19.215], [73.042, 19.135],
                    [73.030, 19.035], [72.942, 19.020], [72.925, 19.110], [72.935, 19.215],
                ]],
            },
        },
        "mangrove_baseline": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "name": "Airoli - Bhandup Mangrove Sanctuary",
                        "sector": "Sector 7",
                        "area_ha": 4320,
                        "source": "Thane Creek Coastal Baseline",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [72.946, 19.172], [72.976, 19.175], [72.985, 19.146],
                            [72.968, 19.132], [72.944, 19.144], [72.946, 19.172],
                        ]],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {
                        "name": "Vikhroli - Kanjurmarg Tidal Belt",
                        "sector": "Sector 5",
                        "area_ha": 3890,
                        "source": "Thane Creek Coastal Baseline",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [72.941, 19.124], [72.969, 19.126], [72.974, 19.088],
                            [72.952, 19.079], [72.938, 19.098], [72.941, 19.124],
                        ]],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {
                        "name": "Ghansoli - Koparkhairane Creek Fringe",
                        "sector": "Sector 3",
                        "area_ha": 2640,
                        "source": "Thane Creek Coastal Baseline",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [72.988, 19.144], [73.012, 19.146], [73.015, 19.104],
                            [72.995, 19.094], [72.984, 19.118], [72.988, 19.144],
                        ]],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {
                        "name": "Vashi - Trombay Southern Mudflats",
                        "sector": "Sector 8",
                        "area_ha": 1600,
                        "source": "Thane Creek Coastal Baseline",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [72.954, 19.071], [72.994, 19.073], [73.003, 19.042],
                            [72.968, 19.036], [72.950, 19.052], [72.954, 19.071],
                        ]],
                    },
                },
            ],
        },
    }

    conn.execute("DELETE FROM study_areas WHERE id != 'thane-creek'")
    conn.execute(
        """
        INSERT OR IGNORE INTO study_areas (
            id, name, region, country, center_lat, center_lng, zoom,
            bbox_json, baseline_area_ha, boundary_geojson, mangrove_baseline_geojson, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            area["id"],
            area["name"],
            area["region"],
            area["country"],
            area["center_lat"],
            area["center_lng"],
            area["zoom"],
            json.dumps(area["bbox"]),
            area["baseline_area_ha"],
            json.dumps(area["boundary"]),
            json.dumps(area["mangrove_baseline"]),
            now,
        ),
    )


def seed_demo_data(conn: sqlite3.Connection) -> None:
    now = "2025-04-25T14:30:00Z"

    thane_history = [
        {"year": "2020", "coveragePct": 54.0, "historicalPct": 56.2, "areaHa": 11820, "gainHa": 140, "lossHa": 210, "ndvi": 0.58},
        {"year": "2021", "coveragePct": 57.5, "historicalPct": 58.1, "areaHa": 11980, "gainHa": 195, "lossHa": 180, "ndvi": 0.60},
        {"year": "2022", "coveragePct": 61.2, "historicalPct": 60.4, "areaHa": 12190, "gainHa": 240, "lossHa": 195, "ndvi": 0.62},
        {"year": "2023", "coveragePct": 65.0, "historicalPct": 62.8, "areaHa": 12340, "gainHa": 225, "lossHa": 260, "ndvi": 0.61},
        {"year": "2024", "coveragePct": 67.2, "historicalPct": 64.9, "areaHa": 12390, "gainHa": 210, "lossHa": 295, "ndvi": 0.60},
        {"year": "2025", "coveragePct": 68.5, "historicalPct": 66.4, "areaHa": 12450, "gainHa": 210, "lossHa": 320, "ndvi": 0.61},
    ]

    cur = conn.execute(
        """
        INSERT INTO satellite_analyses (
            data_mode, study_area_id, satellite_source, analysis_type,
            earlier_start, earlier_end, later_start, later_end,
            total_area_ha, healthy_area_ha, coverage_pct, gain_ha, loss_ha,
            degradation_ha, no_change_ha, change_pct,
            ndvi_earlier, ndvi_later, ndwi_earlier, ndwi_later, nbr_earlier, nbr_later,
            image_count, cloud_cover_pct, source_label, classification_label, quality_note,
            polygons_geojson, history_json, observation_period, processed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "DEMO", "thane-creek", "Thane Creek Monitoring", "Overview Baseline",
            "2022-01-01", "2022-12-31", "2024-01-01", "2024-12-31",
            12450.0, 8820.0, 68.5, 210.0, 320.0, 145.0, 11775.0, -0.88,
            0.64, 0.61, -0.14, -0.09, 0.49, 0.44,
            24, 8.4, "Thane Creek Coastal Monitoring Dataset", "LOCAL",
            "Thane Creek coastal mangrove monitoring baseline.",
            json.dumps({"type": "FeatureCollection", "features": []}),
            json.dumps(thane_history),
            "Jan 2024 - Dec 2024", now,
        ),
    )
    thane_analysis_id = cur.lastrowid

    # Seed pre-built Demo Change Detection runs (no external Copernicus API required)
    demo_runs = [
        (generate_demo_change_detection_run(2021, 2023, "pre_monsoon"), "2025-04-18T10:15:00Z"),
        (generate_demo_change_detection_run(2022, 2024, "dry_winter"), "2025-04-22T14:30:00Z"),
        (generate_demo_change_detection_run(2023, 2025, "dry_winter"), "2025-04-25T16:45:00Z"),
    ]
    for r, ts in demo_runs:
        conn.execute(
            """
            INSERT INTO satellite_analyses (
                data_mode, study_area_id, satellite_source, analysis_type,
                earlier_start, earlier_end, later_start, later_end,
                total_area_ha, healthy_area_ha, coverage_pct, gain_ha, loss_ha,
                degradation_ha, no_change_ha, change_pct,
                ndvi_earlier, ndvi_later, ndwi_earlier, ndwi_later, nbr_earlier, nbr_later,
                image_count, cloud_cover_pct, source_label, classification_label, quality_note,
                polygons_geojson, history_json, observation_period, processed_at,
                previous_year, current_year, previous_acquisition_date, current_acquisition_date,
                ndvi_stats_json, ndwi_stats_json, nbr_stats_json,
                potential_loss_ha, potential_gain_ha, investigation_ha, analysed_area_ha, total_study_area_ha,
                has_reference_dataset, classification_scope, processing_status, error_message,
                raster_paths_json, bounds_json, created_at
            ) VALUES (
                'LIVE', 'thane-creek', ?, 'Demo Change Detection',
                ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?, ?, ?,
                2, ?, ?, 'DEMO', ?,
                ?, '[]', ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?, ?,
                1, ?, 'Completed', NULL,
                ?, ?, ?
            )
            """,
            (
                r["satelliteSource"],
                f"{r['previousYear']}-01-01",
                f"{r['previousYear']}-12-31",
                f"{r['currentYear']}-01-01",
                f"{r['currentYear']}-12-31",
                r["totalStudyAreaHa"],
                r["healthyVegetationHa"],
                round((r["healthyVegetationHa"] / r["totalStudyAreaHa"]) * 100.0, 2),
                r["potentialGainHa"],
                r["potentialLossHa"],
                r["investigationHa"],
                r["waterHa"],
                round(((r["potentialGainHa"] - r["potentialLossHa"]) / r["analysedAreaHa"]) * 100.0, 2),
                r["ndviStats"]["previous"]["mean"],
                r["ndviStats"]["current"]["mean"],
                r["ndwiStats"]["previous"]["mean"],
                r["ndwiStats"]["current"]["mean"],
                r["nbrStats"]["previous"]["mean"],
                r["nbrStats"]["current"]["mean"],
                r["currentCloudPct"],
                r["sourceLabel"],
                r["classificationScope"],
                json.dumps(
                    {
                        "lossPolygons": r["lossPolygons"],
                        "gainPolygons": r["gainPolygons"],
                        "investigationPolygons": r["investigationPolygons"],
                    }
                ),
                r["analysisPeriod"],
                ts,
                r["previousYear"],
                r["currentYear"],
                r["previousAcquisitionDate"],
                r["currentAcquisitionDate"],
                json.dumps(r["ndviStats"]),
                json.dumps(r["ndwiStats"]),
                json.dumps(r["nbrStats"]),
                r["potentialLossHa"],
                r["potentialGainHa"],
                r["investigationHa"],
                r["analysedAreaHa"],
                r["totalStudyAreaHa"],
                r["classificationScope"],
                json.dumps(r["rasterPaths"]),
                json.dumps(r["bounds"]),
                ts,
            ),
        )

    zones = [
        ("Airoli East Creek Fringe (Sector 7)", "Sector 7", 19.157, 72.978, 78, "High", 100,
         [[72.968, 19.166], [72.987, 19.166], [72.987, 19.146], [72.968, 19.146], [72.968, 19.166]],
         [
             {"key": "mangrove_loss", "label": "Mangrove Loss Rate", "rawValue": 4.2, "normalizedScore": 84, "effectiveWeight": 35.0, "unit": "%", "description": "Canopy loss from baseline", "source": "Coastal Dataset"},
             {"key": "coastal_erosion", "label": "Coastal Erosion Risk", "rawValue": 74, "normalizedScore": 74, "effectiveWeight": 25.0, "unit": "index", "description": "Tidal bank retreat exposure", "source": "Coastal Dataset"},
             {"key": "land_use_pressure", "label": "Urban Land-Use Change", "rawValue": 79, "normalizedScore": 79, "effectiveWeight": 25.0, "unit": "index", "description": "Perimeter encroachment pressure", "source": "Coastal Dataset"},
             {"key": "water_quality", "label": "Water Quality Stress", "rawValue": 68, "normalizedScore": 68, "effectiveWeight": 15.0, "unit": "index", "description": "Turbidity & runoff indicator", "source": "Coastal Dataset"},
         ], []),
        ("Vashi - Trombay Shoreline (Sector 8)", "Sector 8", 19.057, 72.985, 72, "High", 100,
         [[72.972, 19.069], [72.998, 19.069], [72.998, 19.044], [72.972, 19.044], [72.972, 19.069]],
         [
             {"key": "mangrove_loss", "label": "Mangrove Loss Rate", "rawValue": 3.6, "normalizedScore": 72, "effectiveWeight": 35.0, "unit": "%", "description": "Canopy loss from baseline", "source": "Coastal Dataset"},
             {"key": "coastal_erosion", "label": "Coastal Erosion Risk", "rawValue": 76, "normalizedScore": 76, "effectiveWeight": 25.0, "unit": "index", "description": "Shoreline erosion risk", "source": "Coastal Dataset"},
             {"key": "land_use_pressure", "label": "Urban Land-Use Change", "rawValue": 69, "normalizedScore": 69, "effectiveWeight": 25.0, "unit": "index", "description": "Corridor pressure", "source": "Coastal Dataset"},
             {"key": "water_quality", "label": "Water Quality Stress", "rawValue": 71, "normalizedScore": 71, "effectiveWeight": 15.0, "unit": "index", "description": "Outfall proximity", "source": "Coastal Dataset"},
         ], []),
        ("Kanjurmarg Tidal Transition (Sector 5)", "Sector 5", 19.111, 72.956, 67, "High", 100,
         [[72.944, 19.123], [72.968, 19.123], [72.968, 19.098], [72.944, 19.098], [72.944, 19.123]],
         [
             {"key": "mangrove_loss", "label": "Mangrove Loss Rate", "rawValue": 2.0, "normalizedScore": 40, "effectiveWeight": 35.0, "unit": "%", "description": "Localized canopy thinning", "source": "Coastal Dataset"},
             {"key": "coastal_erosion", "label": "Coastal Erosion Risk", "rawValue": 72, "normalizedScore": 72, "effectiveWeight": 25.0, "unit": "index", "description": "Tidal scour risk", "source": "Coastal Dataset"},
             {"key": "land_use_pressure", "label": "Urban Land-Use Change", "rawValue": 86, "normalizedScore": 86, "effectiveWeight": 25.0, "unit": "index", "description": "Perimeter pressure", "source": "Coastal Dataset"},
             {"key": "water_quality", "label": "Water Quality Stress", "rawValue": 88, "normalizedScore": 88, "effectiveWeight": 15.0, "unit": "index", "description": "Runoff stress", "source": "Coastal Dataset"},
         ], []),
        ("Ghansoli Creek Edge (Sector 3)", "Sector 3", 19.131, 73.001, 48, "Medium", 85,
         [[72.989, 19.142], [73.012, 19.142], [73.012, 19.116], [72.989, 19.116], [72.989, 19.142]],
         [
             {"key": "mangrove_loss", "label": "Mangrove Loss Rate", "rawValue": 1.4, "normalizedScore": 28, "effectiveWeight": 41.2, "unit": "%", "description": "Minor edge variability", "source": "Coastal Dataset"},
             {"key": "coastal_erosion", "label": "Coastal Erosion Risk", "rawValue": 58, "normalizedScore": 58, "effectiveWeight": 29.4, "unit": "index", "description": "Moderate exposure", "source": "Coastal Dataset"},
             {"key": "land_use_pressure", "label": "Urban Land-Use Change", "rawValue": 66, "normalizedScore": 66, "effectiveWeight": 29.4, "unit": "index", "description": "Urban node expansion", "source": "Coastal Dataset"},
         ], [{"key": "water_quality", "label": "Water Quality Stress", "reason": "Reading unavailable (skipped in score)."}]),
        ("Bhandup - Mulund Inner Creek (Sector 2)", "Sector 2", 19.152, 72.955, 42, "Medium", 100,
         [[72.944, 19.164], [72.966, 19.164], [72.966, 19.139], [72.944, 19.139], [72.944, 19.164]],
         [
             {"key": "mangrove_loss", "label": "Mangrove Loss Rate", "rawValue": 1.1, "normalizedScore": 22, "effectiveWeight": 35.0, "unit": "%", "description": "Minimal thinning", "source": "Coastal Dataset"},
             {"key": "coastal_erosion", "label": "Coastal Erosion Risk", "rawValue": 48, "normalizedScore": 48, "effectiveWeight": 25.0, "unit": "index", "description": "Sheltered channel", "source": "Coastal Dataset"},
             {"key": "land_use_pressure", "label": "Urban Land-Use Change", "rawValue": 54, "normalizedScore": 54, "effectiveWeight": 25.0, "unit": "index", "description": "Buffer encroachment", "source": "Coastal Dataset"},
             {"key": "water_quality", "label": "Water Quality Stress", "rawValue": 58, "normalizedScore": 58, "effectiveWeight": 15.0, "unit": "index", "description": "Stormwater discharge", "source": "Coastal Dataset"},
         ], []),
        ("Central Sanctuary Core (Sector 1)", "Sector 1", 19.172, 72.962, 21, "Low", 100,
         [[72.947, 19.184], [72.976, 19.184], [72.976, 19.165], [72.947, 19.165], [72.947, 19.184]],
         [
             {"key": "mangrove_loss", "label": "Mangrove Loss Rate", "rawValue": 0.3, "normalizedScore": 6, "effectiveWeight": 35.0, "unit": "%", "description": "Dense stable canopy", "source": "Coastal Dataset"},
             {"key": "coastal_erosion", "label": "Coastal Erosion Risk", "rawValue": 26, "normalizedScore": 26, "effectiveWeight": 25.0, "unit": "index", "description": "Protected mudflat", "source": "Coastal Dataset"},
             {"key": "land_use_pressure", "label": "Urban Land-Use Change", "rawValue": 24, "normalizedScore": 24, "effectiveWeight": 25.0, "unit": "index", "description": "Sanctuary buffer", "source": "Coastal Dataset"},
             {"key": "water_quality", "label": "Water Quality Stress", "rawValue": 42, "normalizedScore": 42, "effectiveWeight": 15.0, "unit": "index", "description": "Background turbidity", "source": "Coastal Dataset"},
         ], []),
    ]

    vuln_ids = {}
    for zname, sector, lat, lng, score, cat, comp, geom, inds, excl in zones:
        feature = {
            "type": "Feature",
            "properties": {"zone_name": zname, "sector": sector, "category": cat, "score": score},
            "geometry": {"type": "Polygon", "coordinates": [geom]},
        }
        ind_map = {i["key"]: i for i in inds}
        excl_keys = {e["key"] for e in excl}
        recomputed = compute_vulnerability_score(
            [
                {"key": "mangrove_loss", "label": "Mangrove Loss Rate", "raw_value": ind_map.get("mangrove_loss", {}).get("rawValue"), "min_expected": 0, "max_expected": 5, "weight": 35, "unit": "%", "description": "Canopy loss from baseline", "source": "Coastal Dataset"},
                {"key": "coastal_erosion", "label": "Coastal Erosion Risk", "raw_value": ind_map.get("coastal_erosion", {}).get("rawValue"), "min_expected": 0, "max_expected": 100, "weight": 25, "unit": "index", "description": "Tidal bank retreat exposure", "source": "Coastal Dataset"},
                {"key": "land_use_pressure", "label": "Urban Land-Use Change", "raw_value": ind_map.get("land_use_pressure", {}).get("rawValue"), "min_expected": 0, "max_expected": 100, "weight": 25, "unit": "index", "description": "Urban perimeter pressure", "source": "Coastal Dataset"},
                {"key": "water_quality", "label": "Water Quality Stress", "raw_value": None if "water_quality" in excl_keys else ind_map.get("water_quality", {}).get("rawValue"), "min_expected": 0, "max_expected": 100, "weight": 15, "unit": "index", "description": "Water stress", "source": "Coastal Dataset"},
            ]
        )
        c = conn.execute(
            """
            INSERT INTO vulnerability_assessments (
                data_mode, study_area_id, zone_name, sector_code, latitude, longitude,
                geometry_geojson, score, category, data_completeness_pct,
                indicators_json, excluded_json, confidence_note,
                source_label, classification_label, assessed_at
            ) VALUES ('DEMO', 'thane-creek', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'LOCAL', ?)
            """,
            (
                zname, sector, lat, lng, json.dumps(feature), score, cat, comp,
                json.dumps(inds), json.dumps(excl),
                recomputed["confidence_note"],
                "Thane Creek Risk Model", now,
            ),
        )
        vuln_ids[sector] = c.lastrowid

    alerts_data = [
        ("AL-001", vuln_ids["Sector 7"], "Sector 7 · Airoli East", "Sector 7", 19.157, 72.978, "High",
         "Possible mangrove canopy loss (185 ha decline)",
         "High vulnerability score (78/100) along eastern creek fringe.",
         "Thane Creek Monitoring", "Pending", "2025-04-25T12:15:00Z"),
        ("AL-002", vuln_ids["Sector 8"], "Sector 8 · Vashi Creek Bank", "Sector 8", 19.057, 72.985, "High",
         "High coastal erosion risk and canopy retreat",
         "Combined shoreline erosion index (76) and vulnerability score (72/100).",
         "Thane Creek Monitoring", "Verified", "2025-04-24T16:40:00Z"),
        ("AL-003", vuln_ids["Sector 5"], "Sector 5 · Kanjurmarg Edge", "Sector 5", 19.111, 72.956, "Medium",
         "Possible vegetation degradation and water stress",
         "Elevated water stress index (88) and tidal scour risk.",
         "Thane Creek Monitoring", "Pending", "2025-04-24T10:10:00Z"),
        ("AL-004", vuln_ids["Sector 3"], "Sector 3 · Ghansoli Fringe", "Sector 3", 19.131, 73.001, "Medium",
         "Perimeter urban land-use pressure alert",
         "Buffer encroachment score (66) requires patrol review.",
         "Thane Creek Monitoring", "Needs Inspection", "2025-04-23T09:25:00Z"),
        ("AL-005", vuln_ids["Sector 2"], "Sector 2 · Bhandup Creek", "Sector 2", 19.152, 72.955, "Low",
         "Minor stormwater turbidity anomaly",
         "Water quality indicator at 58; low canopy loss risk.",
         "Thane Creek Monitoring", "Pending", "2025-04-22T15:05:00Z"),
        ("AL-006", vuln_ids["Sector 1"], "Sector 1 · Central Sanctuary", "Sector 1", 19.172, 72.962, "Low",
         "Seasonal tidal inundation false positive",
         "Initial dip caused by high tide inundation during observation.",
         "Thane Creek Monitoring", "Rejected", "2025-04-20T11:30:00Z"),
    ]

    alert_ids = {}
    for code, vid, loc, sec, lat, lng, sev, desc, reason, src, status, dt in alerts_data:
        c = conn.execute(
            """
            INSERT INTO alerts (
                alert_code, data_mode, study_area_id, analysis_id, vulnerability_id,
                location, sector, latitude, longitude, severity, description, reason,
                source_label, classification_label, review_status, created_at, updated_at
            ) VALUES (?, 'DEMO', 'thane-creek', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'LOCAL', ?, ?, ?)
            """,
            (code, thane_analysis_id, vid, loc, sec, lat, lng, sev, desc, reason, src, status, dt, dt),
        )
        alert_ids[code] = c.lastrowid

    conn.execute(
        """
        INSERT INTO expert_reviews (
            alert_id, data_mode, reviewer_name, previous_status, new_status, comment, reviewed_at
        ) VALUES (?, 'DEMO', ?, 'Pending', 'Verified', ?, '2025-04-24T18:00:00Z')
        """,
        (alert_ids["AL-002"], "Dr. A. Deshmukh (Coastal Ecologist)",
         "Confirmed shoreline scouring and mangrove root exposure along Vashi Creek bank."),
    )
