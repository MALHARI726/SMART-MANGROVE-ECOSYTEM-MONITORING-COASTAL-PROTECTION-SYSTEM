import json
from flask import Blueprint, jsonify, render_template
from config import Config
from database.db import get_connection
from services.copernicus_service import search_sentinel2_scenes
from services.environmental_service import fetch_environmental_data
from services.global_mangrove_service import check_gmw_status
from utils.geometry import load_thane_creek_boundary

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
@dashboard_bp.route("/dashboard")
def dashboard_page():
    return render_template("dashboard.html", active_page="dashboard")


@dashboard_bp.route("/api/boundaries")
def get_boundaries():
    sanctuary = load_thane_creek_boundary().__geo_interface__
    osm_file = Config.BOUNDARIES_DIR / "thane_creek_mangroves_osm.geojson"
    osm_mangroves = (
        json.loads(osm_file.read_text(encoding="utf-8"))
        if osm_file.exists()
        else {"type": "FeatureCollection", "features": []}
    )
    return jsonify({
        "bbox": list(Config.THANE_CREEK_BBOX),
        "center": list(Config.THANE_CREEK_CENTER),
        "sanctuary": sanctuary,
        "osm_mangroves": osm_mangroves,
    })


@dashboard_bp.route("/api/dashboard/summary")
def dashboard_summary():
    conn = get_connection()
    try:
        latest_obs = conn.execute(
            """
            SELECT so.observation_date, so.observation_year, so.product_id,
                   ma.total_area, ma.ndvi_mean, ma.ndmi_mean, ma.valid_pixel_ratio, ma.baseline_source
            FROM satellite_observations so
            JOIN mangrove_analysis ma ON ma.observation_id = so.id
            ORDER BY so.observation_date DESC LIMIT 1
            """
        ).fetchone()

        latest_change = conn.execute(
            """
            SELECT cd.*, e.observation_date AS earlier_date, e.product_id AS earlier_product,
                   l.observation_date AS later_date, l.product_id AS later_product
            FROM change_detection cd
            JOIN satellite_observations e ON e.id = cd.earlier_observation
            JOIN satellite_observations l ON l.id = cd.later_observation
            ORDER BY cd.created_at DESC LIMIT 1
            """
        ).fetchone()

        latest_vuln = conn.execute(
            "SELECT * FROM vulnerability_analysis ORDER BY id DESC LIMIT 1"
        ).fetchone()

        latest_env = conn.execute(
            "SELECT * FROM environmental_observations ORDER BY id DESC LIMIT 1"
        ).fetchone()

        recommendations = [
            "Monitor high-risk creek edges regularly.",
            "Protect urban-adjacent mangrove buffers.",
            "Replant native mangroves in degraded mudflats.",
        ]
        if latest_vuln and latest_vuln["recommendations_json"]:
            try:
                parsed = json.loads(latest_vuln["recommendations_json"])
                if isinstance(parsed, list) and parsed:
                    recommendations = parsed[:3]
            except Exception:
                pass

        return jsonify({
            "available": latest_obs is not None,
            "bbox": list(Config.THANE_CREEK_BBOX),
            "center": list(Config.THANE_CREEK_CENTER),
            "latest_observation": dict(latest_obs) if latest_obs else None,
            "change_summary": dict(latest_change) if latest_change else None,
            "vulnerability_summary": dict(latest_vuln) if latest_vuln else None,
            "environmental": dict(latest_env) if latest_env else None,
            "recommendations": recommendations,
        })
    finally:
        conn.close()


@dashboard_bp.route("/api/dashboard/coverage-trend")
def coverage_trend():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT so.observation_date,
                   COALESCE(so.observation_year, CAST(substr(so.observation_date, 1, 4) AS INTEGER)) AS observation_year,
                   so.product_id, ma.total_area, ma.ndvi_mean, ma.ndmi_mean
            FROM satellite_observations so
            JOIN mangrove_analysis ma ON ma.observation_id = so.id
            ORDER BY so.observation_date ASC
            """
        ).fetchall()
        return jsonify({"trend": [dict(r) for r in rows]})
    finally:
        conn.close()


@dashboard_bp.route("/api/dashboard/recent-alerts")
def recent_alerts():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, alert_code, title, description, severity, location,
                   detection_date, area_change_km2, status, evidence_reference
            FROM alerts
            ORDER BY detection_date DESC, id DESC LIMIT 6
            """
        ).fetchall()
        return jsonify({"alerts": [dict(r) for r in rows]})
    finally:
        conn.close()


@dashboard_bp.route("/api/data-sources/status")
def data_sources_status():
    conn = get_connection()
    try:
        datasets = conn.execute("SELECT * FROM dataset_metadata ORDER BY id ASC").fetchall()
        env = conn.execute("SELECT * FROM environmental_observations ORDER BY id DESC LIMIT 1").fetchone()
        return jsonify({
            "datasets": [dict(r) for r in datasets],
            "environmental": dict(env) if env else None,
        })
    finally:
        conn.close()


@dashboard_bp.route("/api/data-sources/sync", methods=["POST"])
def sync_sources():
    scenes = search_sentinel2_scenes()
    gmw = check_gmw_status()
    env = fetch_environmental_data()
    return jsonify({"scenes_found": len(scenes), "gmw": gmw, "environmental": env})
