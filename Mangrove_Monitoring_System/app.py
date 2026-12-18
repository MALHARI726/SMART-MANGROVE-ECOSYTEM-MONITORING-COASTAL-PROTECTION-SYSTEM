import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from flask import Flask, Response, jsonify, render_template, request, send_file

from config import Config
from database.database import get_connection, init_db, reset_demo_data
from modules.alerts import generate_alerts_from_analysis
from modules.expert_review import record_alert_review
from modules.field_reporting import (
    resolve_safe_upload_path,
    save_validated_upload,
    validate_field_report_input,
)
from modules.vulnerability import compute_vulnerability_score
from satellite import (
    ANALYSIS_PERIOD_WINDOWS,
    generate_demo_change_detection_run,
    render_demo_visual_svg,
)
from services.map_service import get_study_areas_list

STUDY_AREA_ID = "thane-creek"
INTERNAL_DATASET_KEY = "DEMO"


def _format_analysis(row) -> dict:
    return {
        "id": row["id"],
        "studyAreaId": row["study_area_id"],
        "totalAreaHa": row["total_area_ha"],
        "healthyAreaHa": row["healthy_area_ha"],
        "coveragePct": row["coverage_pct"],
        "gainHa": row["gain_ha"],
        "lossHa": row["loss_ha"],
        "changePct": row["change_pct"],
        "sourceLabel": row["source_label"],
        "history": json.loads(row["history_json"]),
        "processedAt": row["processed_at"],
    }


def _format_vuln(row) -> dict:
    return {
        "id": row["id"],
        "studyAreaId": row["study_area_id"],
        "zoneName": row["zone_name"],
        "sectorCode": row["sector_code"],
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "geometryGeoJson": json.loads(row["geometry_geojson"]),
        "score": row["score"],
        "category": row["category"],
        "dataCompletenessPct": row["data_completeness_pct"],
        "indicators": json.loads(row["indicators_json"]),
        "excludedIndicators": json.loads(row["excluded_json"]),
        "confidenceNote": row["confidence_note"],
        "sourceLabel": row["source_label"],
        "assessedAt": row["assessed_at"],
    }


def _format_alert(row) -> dict:
    return {
        "id": row["id"],
        "alertCode": row["alert_code"],
        "studyAreaId": row["study_area_id"],
        "location": row["location"],
        "sector": row["sector"],
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "severity": row["severity"],
        "description": row["description"],
        "reason": row["reason"],
        "sourceLabel": row["source_label"],
        "reviewStatus": row["review_status"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def _format_change_detection(row) -> dict:
    ndvi_stats = json.loads(row["ndvi_stats_json"]) if row["ndvi_stats_json"] else {}
    ndwi_stats = json.loads(row["ndwi_stats_json"]) if row["ndwi_stats_json"] else {}
    nbr_stats = json.loads(row["nbr_stats_json"]) if row["nbr_stats_json"] else {}
    raster_paths = json.loads(row["raster_paths_json"]) if row["raster_paths_json"] else {}
    bounds = json.loads(row["bounds_json"]) if row["bounds_json"] else None
    polys = json.loads(row["polygons_geojson"]) if row["polygons_geojson"] else {}

    prev_yr = int(row["previous_year"]) if row["previous_year"] is not None else 2023
    curr_yr = int(row["current_year"]) if row["current_year"] is not None else 2025
    loss_ha = float(row["potential_loss_ha"] or 0.0)
    gain_ha = float(row["potential_gain_ha"] or 0.0)
    area_lost_km2 = round(loss_ha / 100.0, 1)
    area_gained_km2 = round(gain_ha / 100.0, 1)
    start_baseline_km2 = round(88.2 + max(0, 2023 - prev_yr) * 0.9, 1)
    net_delta_km2 = round(area_gained_km2 - area_lost_km2, 1)
    area_change_pct = round((net_delta_km2 / start_baseline_km2) * 100.0, 1)
    year_gap = max(1, curr_yr - prev_yr)
    trend_series = [
        {
            "year": yr,
            "areaKm2": round(start_baseline_km2 + net_delta_km2 * ((yr - prev_yr) / year_gap), 1),
        }
        for yr in range(prev_yr, curr_yr + 1)
    ]

    return {
        "id": row["id"],
        "studyAreaId": row["study_area_id"],
        "previousYear": row["previous_year"],
        "currentYear": row["current_year"],
        "analysisPeriod": row["observation_period"],
        "satelliteSource": row["satellite_source"],
        "previousAcquisitionDate": row["previous_acquisition_date"],
        "currentAcquisitionDate": row["current_acquisition_date"],
        "totalStudyAreaHa": row["total_study_area_ha"] or row["total_area_ha"],
        "analysedAreaHa": row["analysed_area_ha"],
        "potentialLossHa": row["potential_loss_ha"],
        "potentialGainHa": row["potential_gain_ha"],
        "investigationHa": row["investigation_ha"],
        "healthyVegetationHa": row["healthy_area_ha"],
        "areaChangePct": area_change_pct,
        "areaLostKm2": area_lost_km2,
        "areaGainedKm2": area_gained_km2,
        "trendSeries": trend_series,
        "insights": {
            "summary": f"Mangrove cover decreased by {abs(area_change_pct)}% between {prev_yr} and {curr_yr}.",
            "lossLocation": "Major loss is observed in the northern Airoli & Vashi-Trombay coastal sectors.",
            "gainLocation": "A small gain is visible in the sheltered central sanctuary channel.",
            "recommendation": "Immediate monitoring is recommended to prevent further loss.",
        },
        "hasReferenceDataset": bool(row["has_reference_dataset"]),
        "classificationScope": row["classification_scope"],
        "ndviStats": ndvi_stats,
        "ndwiStats": ndwi_stats,
        "nbrStats": nbr_stats,
        "rasterPaths": raster_paths,
        "bounds": bounds,
        "lossPolygons": polys.get("lossPolygons", {"type": "FeatureCollection", "features": []}),
        "gainPolygons": polys.get("gainPolygons", {"type": "FeatureCollection", "features": []}),
        "investigationPolygons": polys.get("investigationPolygons", {"type": "FeatureCollection", "features": []}),
        "processingStatus": row["processing_status"],
        "errorMessage": row["error_message"],
        "sourceLabel": row["source_label"],
        "confidenceNote": row["quality_note"],
        "createdAt": row["created_at"] or row["processed_at"],
    }


def create_app(test_config: Optional[dict] = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    Config.ensure_directories()
    db_path = Path(app.config["DATABASE_PATH"])
    upload_dir = Path(app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    init_db(db_path)

    # ---------- HTML Page Routes (Overview, Change Detection, Vulnerability Map, Alerts & Verification) ----------
    @app.get("/")
    @app.get("/dashboard")
    def dashboard_page():
        return render_template("dashboard.html", active_page="dashboard")

    @app.get("/change-detection")
    def change_detection_page():
        return render_template("change_detection.html", active_page="change_detection")

    @app.get("/vulnerability")
    def vulnerability_page():
        return render_template("vulnerability_map.html", active_page="vulnerability")

    @app.get("/alerts")
    def alerts_page():
        return render_template("alerts_verification.html", active_page="alerts")

    # ---------- API Endpoints (Thane Creek Monitoring Data) ----------
    @app.get("/api/study-areas")
    def api_study_areas():
        conn = get_connection(db_path)
        try:
            areas = [a for a in get_study_areas_list(conn) if a["id"] == STUDY_AREA_ID]
            return jsonify({"studyAreas": areas})
        finally:
            conn.close()

    @app.post("/api/baseline/reset")
    def api_baseline_reset():
        reset_demo_data(db_path)
        return jsonify({"ok": True, "message": "Thane Creek monitoring dataset reset to baseline."})

    @app.get("/api/dashboard")
    def api_dashboard():
        conn = get_connection(db_path)
        try:
            area = conn.execute("SELECT * FROM study_areas WHERE id = ?", (STUDY_AREA_ID,)).fetchone()
            latest_sat = conn.execute(
                """
                SELECT * FROM satellite_analyses
                WHERE data_mode = 'DEMO' AND study_area_id = ?
                ORDER BY processed_at DESC, id DESC LIMIT 1
                """,
                (STUDY_AREA_ID,),
            ).fetchone()
            vuln_rows = conn.execute(
                """
                SELECT * FROM vulnerability_assessments
                WHERE data_mode = 'DEMO' AND study_area_id = ?
                ORDER BY score DESC, assessed_at DESC
                """,
                (STUDY_AREA_ID,),
            ).fetchall()
            alert_rows = conn.execute(
                """
                SELECT * FROM alerts
                WHERE data_mode = 'DEMO' AND study_area_id = ?
                ORDER BY created_at DESC LIMIT 20
                """,
                (STUDY_AREA_ID,),
            ).fetchall()

            latest_live_sat = conn.execute(
                """
                SELECT * FROM satellite_analyses
                WHERE data_mode = 'LIVE' AND study_area_id = ? AND processing_status = 'Completed'
                ORDER BY processed_at DESC, id DESC LIMIT 1
                """,
                (STUDY_AREA_ID,),
            ).fetchone()
            live_history = conn.execute(
                """
                SELECT id, previous_year, current_year, observation_period, potential_loss_ha, potential_gain_ha,
                       analysed_area_ha, processing_status, satellite_source, created_at
                FROM satellite_analyses
                WHERE data_mode = 'LIVE' AND study_area_id = ?
                ORDER BY processed_at DESC, id DESC LIMIT 5
                """,
                (STUDY_AREA_ID,),
            ).fetchall()

            high_cnt = sum(1 for v in vuln_rows if v["category"] == "High")
            med_cnt = sum(1 for v in vuln_rows if v["category"] == "Medium")
            low_cnt = sum(1 for v in vuln_rows if v["category"] == "Low")
            active_alerts = sum(1 for a in alert_rows if a["review_status"] in ("Pending", "Needs Inspection"))
            verified_alerts = sum(1 for a in alert_rows if a["review_status"] == "Verified")

            live_sat_formatted = _format_change_detection(latest_live_sat) if latest_live_sat else None
            effective_loss = (
                live_sat_formatted["potentialLossHa"]
                if live_sat_formatted and live_sat_formatted.get("potentialLossHa") is not None
                else (latest_sat["loss_ha"] if latest_sat else 320)
            )

            return jsonify(
                {
                    "studyArea": {
                        "id": area["id"],
                        "name": area["name"],
                        "region": area["region"],
                        "country": area["country"],
                        "centerLat": area["center_lat"],
                        "centerLng": area["center_lng"],
                        "zoom": area["zoom"],
                        "baselineAreaHa": area["baseline_area_ha"],
                        "boundaryGeoJson": json.loads(area["boundary_geojson"]),
                        "mangroveBaselineGeoJson": json.loads(area["mangrove_baseline_geojson"]),
                    },
                    "summary": {
                        "totalMangroveAreaHa": latest_sat["total_area_ha"] if latest_sat else area["baseline_area_ha"],
                        "mangroveCoveragePct": latest_sat["coverage_pct"] if latest_sat else 68.5,
                        "healthyAreaHa": latest_sat["healthy_area_ha"] if latest_sat else 8820,
                        "detectedLossHa": effective_loss,
                        "potentialGainHa": live_sat_formatted["potentialGainHa"] if live_sat_formatted else None,
                        "changePct": latest_sat["change_pct"] if latest_sat else -0.88,
                        "vulnerabilityHotspots": high_cnt,
                        "activeAlerts": active_alerts,
                        "verifiedAlerts": verified_alerts,
                        "monitoredSectors": len(vuln_rows),
                        "lastUpdated": (
                            live_sat_formatted["createdAt"]
                            if live_sat_formatted
                            else (latest_sat["processed_at"] if latest_sat else None)
                        ),
                        "sourceLabel": (
                            live_sat_formatted["satelliteSource"]
                            if live_sat_formatted
                            else "Thane Creek Coastal Monitoring Dataset"
                        ),
                    },
                    "latestAnalysis": _format_analysis(latest_sat) if latest_sat else None,
                    "latestSatelliteChange": live_sat_formatted,
                    "satelliteHistory": [
                        {
                            "id": r["id"],
                            "previousYear": r["previous_year"],
                            "currentYear": r["current_year"],
                            "period": r["observation_period"],
                            "potentialLossHa": r["potential_loss_ha"],
                            "potentialGainHa": r["potential_gain_ha"],
                            "analysedAreaHa": r["analysed_area_ha"],
                            "status": r["processing_status"],
                            "source": r["satellite_source"],
                            "createdAt": r["created_at"],
                        }
                        for r in live_history
                    ],
                    "vulnerabilityDistribution": {"low": low_cnt, "medium": med_cnt, "high": high_cnt, "total": len(vuln_rows)},
                    "vulnerabilityZones": [_format_vuln(v) for v in vuln_rows],
                    "recentAlerts": [_format_alert(a) for a in alert_rows[:6]],
                }
            )
        finally:
            conn.close()

    # ---------- Demo Change Detection Endpoints (Thane Creek Sample Data) ----------
    @app.get("/api/change-detection")
    def api_get_change_detection():
        conn = get_connection(db_path)
        try:
            area = conn.execute("SELECT * FROM study_areas WHERE id = ?", (STUDY_AREA_ID,)).fetchone()
            rows = conn.execute(
                """
                SELECT * FROM satellite_analyses
                WHERE data_mode = 'LIVE' AND study_area_id = ?
                ORDER BY processed_at DESC, id DESC LIMIT 20
                """,
                (STUDY_AREA_ID,),
            ).fetchall()
            history = [_format_change_detection(r) for r in rows]
            latest = next((item for item in history if item["processingStatus"] == "Completed"), history[0] if history else None)
            return jsonify(
                {
                    "studyArea": {
                        "id": area["id"],
                        "name": area["name"],
                        "region": area["region"],
                        "country": area["country"],
                        "centerLat": area["center_lat"],
                        "centerLng": area["center_lng"],
                        "zoom": area["zoom"],
                        "baselineAreaHa": area["baseline_area_ha"],
                        "boundaryGeoJson": json.loads(area["boundary_geojson"]),
                        "mangroveBaselineGeoJson": json.loads(area["mangrove_baseline_geojson"]),
                    },
                    "demoMode": True,
                    "credentialsConfigured": True,
                    "setupInstructions": "",
                    "periods": [
                        {"key": k, "label": v[2]} for k, v in ANALYSIS_PERIOD_WINDOWS.items()
                    ],
                    "latest": latest,
                    "history": history,
                }
            )
        finally:
            conn.close()

    @app.post("/api/change-detection/run")
    def api_run_change_detection():
        body = request.get_json(silent=True) or {}
        try:
            previous_year = int(body.get("previousYear", 2022))
            current_year = int(body.get("currentYear", 2024))
            analysis_period = str(body.get("analysisPeriod", "dry_winter"))
            max_cloud_pct = float(body.get("maxCloudPct", Config.SENTINEL_MAX_CLOUD_PCT))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Invalid year, period, or cloud-cover parameters."}), 400

        if previous_year < 2016 or current_year > 2030 or previous_year >= current_year:
            return jsonify(
                {"ok": False, "error": "Select valid comparison years (2016 or later) with Previous Year earlier than Current Year."}
            ), 400
        if analysis_period not in ANALYSIS_PERIOD_WINDOWS:
            return jsonify({"ok": False, "error": "Invalid analysis period selected."}), 400
        if max_cloud_pct < 1 or max_cloud_pct > 100:
            return jsonify({"ok": False, "error": "Max cloud cover must be between 1 and 100."}), 400

        result = generate_demo_change_detection_run(previous_year, current_year, analysis_period)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        conn = get_connection(db_path)
        try:
            cur = conn.execute(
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
                    'LIVE', ?, ?, 'Demo Change Detection',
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
                    STUDY_AREA_ID,
                    result["satelliteSource"],
                    f"{previous_year}-01-01",
                    f"{previous_year}-12-31",
                    f"{current_year}-01-01",
                    f"{current_year}-12-31",
                    result["totalStudyAreaHa"],
                    result["healthyVegetationHa"],
                    round((result["healthyVegetationHa"] / result["totalStudyAreaHa"]) * 100.0, 2),
                    result["potentialGainHa"],
                    result["potentialLossHa"],
                    result["investigationHa"],
                    result["waterHa"],
                    round(((result["potentialGainHa"] - result["potentialLossHa"]) / result["analysedAreaHa"]) * 100.0, 2),
                    result["ndviStats"]["previous"]["mean"],
                    result["ndviStats"]["current"]["mean"],
                    result["ndwiStats"]["previous"]["mean"],
                    result["ndwiStats"]["current"]["mean"],
                    result["nbrStats"]["previous"]["mean"],
                    result["nbrStats"]["current"]["mean"],
                    result["currentCloudPct"],
                    result["sourceLabel"],
                    result["classificationScope"],
                    json.dumps(
                        {
                            "lossPolygons": result["lossPolygons"],
                            "gainPolygons": result["gainPolygons"],
                            "investigationPolygons": result["investigationPolygons"],
                        }
                    ),
                    result["analysisPeriod"],
                    now,
                    result["previousYear"],
                    result["currentYear"],
                    result["previousAcquisitionDate"],
                    result["currentAcquisitionDate"],
                    json.dumps(result["ndviStats"]),
                    json.dumps(result["ndwiStats"]),
                    json.dumps(result["nbrStats"]),
                    result["potentialLossHa"],
                    result["potentialGainHa"],
                    result["investigationHa"],
                    result["analysedAreaHa"],
                    result["totalStudyAreaHa"],
                    result["classificationScope"],
                    json.dumps(result["rasterPaths"]),
                    json.dumps(result["bounds"]),
                    now,
                ),
            )
            conn.commit()
            saved_row = conn.execute("SELECT * FROM satellite_analyses WHERE id = ?", (cur.lastrowid,)).fetchone()
            return jsonify({"ok": True, "analysis": _format_change_detection(saved_row), "alertsGenerated": 0}), 201
        finally:
            conn.close()

    @app.get("/api/change-detection/visual/<variant>")
    def api_change_detection_visual(variant: str):
        allowed = {"prev_rgb.svg", "curr_rgb.svg", "ndvi.svg", "ndwi.svg", "nbr.svg", "change.svg"}
        if variant not in allowed:
            return jsonify({"error": "Visual layer not found."}), 404
        try:
            prev_yr = int(request.args.get("prev", 2022))
            curr_yr = int(request.args.get("curr", 2024))
        except ValueError:
            prev_yr, curr_yr = 2022, 2024
        period = request.args.get("period", "dry_winter")
        svg = render_demo_visual_svg(variant, prev_yr, curr_yr, period)
        return Response(svg, mimetype="image/svg+xml")

    @app.get("/api/vulnerability")
    def api_get_vulnerability():
        category = request.args.get("category", "All")
        conn = get_connection(db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM vulnerability_assessments WHERE data_mode = 'DEMO' AND study_area_id = ? ORDER BY score DESC",
                (STUDY_AREA_ID,),
            ).fetchall()
            zones = [_format_vuln(r) for r in rows]
            filtered = [z for z in zones if category == "All" or z["category"] == category]
            comp_avg = round(sum(z["dataCompletenessPct"] for z in zones) / len(zones)) if zones else 0
            return jsonify(
                {
                    "zones": filtered,
                    "summary": {
                        "totalAssessed": len(zones),
                        "lowCount": sum(1 for z in zones if z["category"] == "Low"),
                        "mediumCount": sum(1 for z in zones if z["category"] == "Medium"),
                        "highCount": sum(1 for z in zones if z["category"] == "High"),
                        "dataCompletenessPct": comp_avg,
                        "latestAssessmentDate": zones[0]["assessedAt"] if zones else None,
                    },
                }
            )
        finally:
            conn.close()

    @app.post("/api/vulnerability/assess")
    def api_assess_vulnerability():
        body = request.get_json(silent=True) or {}
        w = body.get("weights") or {}
        weights = {
            "mangroveLoss": float(w.get("mangroveLoss", 35)),
            "coastalErosion": float(w.get("coastalErosion", 25)),
            "landUse": float(w.get("landUse", 25)),
            "waterQuality": float(w.get("waterQuality", 15)),
        }

        conn = get_connection(db_path)
        try:
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            rows = conn.execute(
                "SELECT * FROM vulnerability_assessments WHERE data_mode = 'DEMO' AND study_area_id = ?",
                (STUDY_AREA_ID,),
            ).fetchall()
            for r in rows:
                inds = {i["key"]: i for i in json.loads(r["indicators_json"])}
                excl = {e["key"] for e in json.loads(r["excluded_json"])}
                recomputed = compute_vulnerability_score(
                    [
                        {"key": "mangrove_loss", "label": "Mangrove Loss Rate", "raw_value": inds.get("mangrove_loss", {}).get("rawValue"), "min_expected": 0, "max_expected": 5, "weight": weights["mangroveLoss"], "unit": "%", "description": "Canopy loss", "source": "Coastal Dataset"},
                        {"key": "coastal_erosion", "label": "Coastal Erosion Risk", "raw_value": inds.get("coastal_erosion", {}).get("rawValue"), "min_expected": 0, "max_expected": 100, "weight": weights["coastalErosion"], "unit": "index", "description": "Shoreline erosion", "source": "Coastal Dataset"},
                        {"key": "land_use_pressure", "label": "Urban Land-Use Change", "raw_value": inds.get("land_use_pressure", {}).get("rawValue"), "min_expected": 0, "max_expected": 100, "weight": weights["landUse"], "unit": "index", "description": "Urban pressure", "source": "Coastal Dataset"},
                        {"key": "water_quality", "label": "Water Quality Stress", "raw_value": None if "water_quality" in excl else inds.get("water_quality", {}).get("rawValue"), "min_expected": 0, "max_expected": 100, "weight": weights["waterQuality"], "unit": "index", "description": "Water quality", "source": "Coastal Dataset"},
                    ]
                )
                conn.execute(
                    """
                    UPDATE vulnerability_assessments
                    SET score = ?, category = ?, data_completeness_pct = ?, indicators_json = ?,
                        excluded_json = ?, confidence_note = ?, assessed_at = ?
                    WHERE id = ? AND data_mode = 'DEMO'
                    """,
                    (
                        recomputed["score"], recomputed["category"], recomputed["data_completeness_pct"],
                        json.dumps(recomputed["contributing_indicators"]), json.dumps(recomputed["excluded_indicators"]),
                        recomputed["confidence_note"], now, r["id"],
                    ),
                )
            conn.commit()
            return jsonify({"sufficientData": True, "message": "Recalculated Thane Creek vulnerability scores."})
        finally:
            conn.close()

    @app.get("/api/alerts")
    def api_get_alerts():
        status_filter = request.args.get("status", "All")
        severity_filter = request.args.get("severity", "All")
        search = request.args.get("q", "").strip().lower()

        conn = get_connection(db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM alerts WHERE data_mode = 'DEMO' AND study_area_id = ? ORDER BY created_at DESC",
                (STUDY_AREA_ID,),
            ).fetchall()
            rev_rows = conn.execute(
                "SELECT * FROM expert_reviews WHERE data_mode = 'DEMO' ORDER BY reviewed_at DESC"
            ).fetchall()
            rev_map = {}
            for rv in rev_rows:
                rev_map.setdefault(rv["alert_id"], []).append(
                    {
                        "id": rv["id"],
                        "reviewerName": rv["reviewer_name"],
                        "previousStatus": rv["previous_status"],
                        "newStatus": rv["new_status"],
                        "comment": rv["comment"],
                        "reviewedAt": rv["reviewed_at"],
                    }
                )

            all_alerts = []
            for r in rows:
                d = _format_alert(r)
                d["reviewHistory"] = rev_map.get(r["id"], [])
                all_alerts.append(d)

            filtered = []
            for a in all_alerts:
                if status_filter == "Active" and a["reviewStatus"] not in ("Pending", "Needs Inspection"):
                    continue
                if status_filter not in ("All", "Active") and a["reviewStatus"] != status_filter:
                    continue
                if severity_filter != "All" and a["severity"] != severity_filter:
                    continue
                if search and search not in a["alertCode"].lower() and search not in a["location"].lower() and search not in a["description"].lower():
                    continue
                filtered.append(a)

            return jsonify(
                {
                    "alerts": filtered,
                    "counts": {
                        "total": len(all_alerts),
                        "high": sum(1 for a in all_alerts if a["severity"] == "High"),
                        "medium": sum(1 for a in all_alerts if a["severity"] == "Medium"),
                        "low": sum(1 for a in all_alerts if a["severity"] == "Low"),
                        "pending": sum(1 for a in all_alerts if a["reviewStatus"] in ("Pending", "Needs Inspection")),
                        "verified": sum(1 for a in all_alerts if a["reviewStatus"] == "Verified"),
                        "rejected": sum(1 for a in all_alerts if a["reviewStatus"] == "Rejected"),
                    },
                }
            )
        finally:
            conn.close()

    @app.post("/api/alerts/generate")
    def api_generate_alerts():
        conn = get_connection(db_path)
        try:
            created = generate_alerts_from_analysis(conn, INTERNAL_DATASET_KEY, STUDY_AREA_ID)
            return jsonify(
                {
                    "ok": True,
                    "createdCount": created,
                    "message": (
                        f"Generated {created} new Thane Creek alert(s)."
                        if created > 0
                        else "No new alerts created (all current zones already screened)."
                    ),
                }
            )
        finally:
            conn.close()

    @app.post("/api/alerts/<int:alert_id>/review")
    def api_review_alert(alert_id: int):
        body = request.get_json(silent=True) or {}
        new_status = body.get("newStatus", "")
        reviewer = body.get("reviewerName", "")
        comment = body.get("comment", "")

        conn = get_connection(db_path)
        try:
            ok, msg = record_alert_review(conn, alert_id, INTERNAL_DATASET_KEY, new_status, reviewer, comment)
            if not ok:
                return jsonify({"error": msg}), 400
            return jsonify({"ok": True, "message": msg})
        finally:
            conn.close()

    @app.post("/api/field-reports")
    def api_submit_field_report():
        location = request.form.get("location", "").strip()
        try:
            latitude = float(request.form.get("latitude", ""))
            longitude = float(request.form.get("longitude", ""))
        except ValueError:
            return jsonify({"error": "Valid numeric latitude and longitude are required."}), 400
        issue_type = request.form.get("issueType", "").strip()
        description = request.form.get("description", "").strip()

        ok, err_msg = validate_field_report_input(location, latitude, longitude, issue_type, description)
        if not ok:
            return jsonify({"error": err_msg}), 400

        safe_filename = None
        photo_url = None
        uploaded = request.files.get("photo")
        if uploaded and uploaded.filename:
            raw_bytes = uploaded.read()
            valid_file, safe_filename, file_err = save_validated_upload(
                raw_bytes, uploaded.filename, uploaded.mimetype or "", upload_dir
            )
            if not valid_file:
                return jsonify({"error": file_err}), 400
            photo_url = f"/api/uploads/{safe_filename}"

        conn = get_connection(db_path)
        try:
            cnt = conn.execute("SELECT COUNT(*) AS c FROM field_reports WHERE data_mode = 'DEMO'").fetchone()["c"]
            code = f"FR-{101 + cnt}"
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            cur = conn.execute(
                """
                INSERT INTO field_reports (
                    report_code, data_mode, study_area_id, location, latitude, longitude,
                    issue_type, description, photo_filename, photo_url,
                    review_status, reviewer_comment, source_label, classification_label,
                    created_at, updated_at
                ) VALUES (?, 'DEMO', ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', NULL, 'Field Observation', 'LOCAL', ?, ?)
                """,
                (code, STUDY_AREA_ID, location, latitude, longitude, issue_type, description, safe_filename, photo_url, now, now),
            )
            conn.commit()
            return jsonify({"ok": True, "reportCode": code, "id": cur.lastrowid}), 201
        finally:
            conn.close()

    @app.get("/api/uploads/<path:filename>")
    def api_serve_upload(filename: str):
        safe_path = resolve_safe_upload_path(filename, upload_dir)
        if not safe_path:
            return jsonify({"error": "Invalid or missing uploaded file."}), 400
        return send_file(safe_path)

    return app


if __name__ == "__main__":
    flask_app = create_app()
    flask_app.run(host="0.0.0.0", port=Config.PORT, debug=Config.DEBUG)
