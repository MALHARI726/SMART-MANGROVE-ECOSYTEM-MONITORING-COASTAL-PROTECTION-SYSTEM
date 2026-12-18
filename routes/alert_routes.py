import json
from flask import Blueprint, jsonify, render_template, request
from database.db import get_connection

alert_bp = Blueprint("alerts", __name__)


@alert_bp.route("/alerts-verification")
def alerts_verification_page():
    return render_template("alerts_verification.html", active_page="alerts_verification")


def _format_alert(row) -> dict:
    d = dict(row)
    if d.get("change_boundary_geojson"):
        try:
            d["change_boundary"] = json.loads(d["change_boundary_geojson"])
        except Exception:
            d["change_boundary"] = None
    return d


@alert_bp.route("/api/alerts")
def get_alerts():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT a.*, v.verification_status, v.notes, v.analyst_name, v.verified_at
            FROM alerts a
            LEFT JOIN verification v ON v.id = (
                SELECT id FROM verification WHERE alert_id = a.id ORDER BY id DESC LIMIT 1
            )
            ORDER BY a.detection_date DESC, a.id DESC
            """
        ).fetchall()
        return jsonify({"alerts": [_format_alert(r) for r in rows]})
    finally:
        conn.close()


@alert_bp.route("/api/alerts/filter")
def filter_alerts():
    severity = request.args.get("severity")
    status = request.args.get("status")
    query = """
        SELECT a.*, v.verification_status, v.notes, v.analyst_name, v.verified_at
        FROM alerts a
        LEFT JOIN verification v ON v.id = (
            SELECT id FROM verification WHERE alert_id = a.id ORDER BY id DESC LIMIT 1
        )
        WHERE 1=1
    """
    params: list = []
    if severity and severity != "All":
        query += " AND a.severity = ?"
        params.append(severity)
    if status and status != "All":
        query += " AND a.status = ?"
        params.append(status)
    query += " ORDER BY a.detection_date DESC, a.id DESC"

    conn = get_connection()
    try:
        rows = conn.execute(query, params).fetchall()
        return jsonify({"alerts": [_format_alert(r) for r in rows]})
    finally:
        conn.close()
