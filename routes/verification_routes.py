from datetime import datetime, timezone
from flask import Blueprint, jsonify, request
from database.db import get_connection
from services.verification_service import update_verification
from utils.validators import validate_verification_status

verification_bp = Blueprint("verification", __name__)


@verification_bp.route("/api/verification/update", methods=["POST"])
def update_verification_route():
    payload = request.get_json(silent=True) or {}
    alert_id = payload.get("alert_id") or payload.get("alertId")
    status = payload.get("status")
    notes = payload.get("notes", "")
    analyst_name = payload.get("analyst_name") or payload.get("analystName") or "Analyst"

    if not isinstance(alert_id, int):
        return jsonify({"error": "Valid integer alert_id is required."}), 400
    ok, msg = validate_verification_status(status)
    if not ok:
        return jsonify({"error": msg}), 400

    try:
        res = update_verification(alert_id, status, notes, analyst_name)
        return jsonify({"success": True, **res})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


@verification_bp.route("/api/verification/verify-all", methods=["POST"])
def verify_all_route():
    payload = request.get_json(silent=True) or {}
    analyst_name = payload.get("analyst_name") or payload.get("analystName") or "Analyst"
    conn = get_connection()
    try:
        pending = conn.execute(
            "SELECT id FROM alerts WHERE status IN ('Pending', 'Under Review')"
        ).fetchall()
        now = datetime.now(timezone.utc).isoformat()
        for row in pending:
            conn.execute("UPDATE alerts SET status = 'Verified' WHERE id = ?", (row["id"],))
            conn.execute(
                """
                INSERT INTO verification (alert_id, verification_status, notes, analyst_name, verified_at)
                VALUES (?, 'Verified', 'Confirmed by analyst via batch verification.', ?, ?)
                """,
                (row["id"], analyst_name, now),
            )
        conn.commit()
        return jsonify({"success": True, "verified_count": len(pending), "verified_at": now})
    finally:
        conn.close()
