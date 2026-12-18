import json
from flask import Blueprint, jsonify, render_template, request
from database.db import get_connection
from services.change_detection import detect_changes
from services.copernicus_service import search_sentinel2_scenes
from utils.validators import validate_observation_pair

change_detection_bp = Blueprint("change_detection", __name__)


@change_detection_bp.route("/change-detection")
def change_detection_page():
    return render_template("change_detection.html", active_page="change_detection")


@change_detection_bp.route("/api/change-detection/observations")
def get_observations():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT so.id, so.observation_date,
                   COALESCE(so.observation_year, CAST(substr(so.observation_date, 1, 4) AS INTEGER)) AS observation_year,
                   so.product_id, so.visual_path, so.processing_status,
                   ma.total_area, ma.ndvi_mean, ma.ndmi_mean
            FROM satellite_observations so
            JOIN mangrove_analysis ma ON ma.observation_id = so.id
            ORDER BY so.observation_date ASC
            """
        ).fetchall()
        if not rows:
            rows = conn.execute(
                """
                SELECT id, observation_date,
                       COALESCE(observation_year, CAST(substr(observation_date, 1, 4) AS INTEGER)) AS observation_year,
                       product_id, visual_path, processing_status
                FROM satellite_observations
                ORDER BY observation_date ASC
                """
            ).fetchall()
        if not rows:
            scenes = search_sentinel2_scenes()
            return jsonify({"observations": scenes})
        return jsonify({"observations": [dict(r) for r in rows]})
    finally:
        conn.close()


@change_detection_bp.route("/api/change-detection/analyze", methods=["POST"])
def analyze_changes():
    payload = request.get_json(silent=True) or {}
    earlier_id = payload.get("earlier_product_id") or payload.get("earlierProductId")
    later_id = payload.get("later_product_id") or payload.get("laterProductId")
    ok, msg = validate_observation_pair(earlier_id, later_id)
    if not ok:
        return jsonify({"error": msg}), 400

    conn = get_connection()
    try:
        earlier_row = conn.execute(
            "SELECT * FROM satellite_observations WHERE product_id = ?", (earlier_id,)
        ).fetchone()
        later_row = conn.execute(
            "SELECT * FROM satellite_observations WHERE product_id = ?", (later_id,)
        ).fetchone()
    finally:
        conn.close()

    if earlier_row and later_row:
        earlier_scene = dict(earlier_row)
        later_scene = dict(later_row)
    else:
        scenes = search_sentinel2_scenes()
        earlier_scene = next((s for s in scenes if s["product_id"] == earlier_id), None)
        later_scene = next((s for s in scenes if s["product_id"] == later_id), None)

    if not earlier_scene or not later_scene:
        return jsonify({"error": "Selected Sentinel-2 product IDs not found."}), 404

    result = detect_changes(earlier_scene, later_scene)
    return jsonify({"result": result})


@change_detection_bp.route("/api/change-detection/results")
def get_results():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT cd.*,
                   e.observation_date AS earlier_date,
                   COALESCE(e.observation_year, CAST(substr(e.observation_date, 1, 4) AS INTEGER)) AS earlier_year,
                   e.product_id AS earlier_product_id, e.visual_path AS earlier_visual_path,
                   l.observation_date AS later_date,
                   COALESCE(l.observation_year, CAST(substr(l.observation_date, 1, 4) AS INTEGER)) AS later_year,
                   l.product_id AS later_product_id, l.visual_path AS later_visual_path
            FROM change_detection cd
            JOIN satellite_observations e ON e.id = cd.earlier_observation
            JOIN satellite_observations l ON l.id = cd.later_observation
            ORDER BY cd.created_at DESC LIMIT 10
            """
        ).fetchall()
        formatted = []
        for r in rows:
            d = dict(r)
            d["before_image_path"] = d.get("before_image_path") or d.get("earlier_visual_path")
            d["after_image_path"] = d.get("after_image_path") or d.get("later_visual_path")
            try:
                d["insights"] = json.loads(d["insights_json"]) if d.get("insights_json") else []
            except Exception:
                d["insights"] = []
            try:
                d["sectorHotspots"] = json.loads(d["sector_summary"]) if d.get("sector_summary") else []
            except Exception:
                d["sectorHotspots"] = []
            formatted.append(d)
        return jsonify({"results": formatted})
    finally:
        conn.close()
