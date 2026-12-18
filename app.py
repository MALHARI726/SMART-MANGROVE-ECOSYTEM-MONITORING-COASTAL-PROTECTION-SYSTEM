"""Flask web application for Smart Mangrove Ecosystem Monitoring and Coastal Protection System."""

import os
from pathlib import Path
from typing import Any, Dict

from flask import Flask, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

from backend.alert_manager import get_alert_by_id, get_alert_counts, list_alerts
from backend.data_collector import get_latest_environment, refresh_live_environment
from backend.map_generator import get_alert_focus_cells, get_map_payload
from backend.report_generator import generate_csv_report, generate_html_report
from backend.satellite_analysis import (
    analyze_change_period,
    get_available_baselines,
    process_ndvi_upload,
)
from backend.verification import save_alert_note, update_alert_status, verify_all_pending
from backend.vulnerability_analysis import get_vulnerability_summary
from config import Config
from database import init_db


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    # Ensure SQLite database and seed data exist on startup
    init_db(app.config["DATABASE_PATH"])

    def base_context(active_page: str) -> Dict[str, Any]:
        counts = get_alert_counts()
        return {
            "active_page": active_page,
            "display_date": Config.DISPLAY_DATE,
            "site_name": Config.SITE_NAME,
            "pending_alerts_count": counts["pending"],
            "alert_counts": counts,
            "nav_dashboard_class": "active" if active_page == "dashboard" else "",
            "nav_change_class": "active" if active_page == "change_detection" else "",
            "nav_vulnerability_class": "active" if active_page == "vulnerability_map" else "",
            "nav_alerts_class": "active" if active_page == "alerts" else "",
        }

    # ----------------- HTML PAGE ROUTES -----------------

    @app.route("/")
    @app.route("/dashboard")
    def dashboard_page():
        return render_template("dashboard.html", **base_context("dashboard"))

    @app.route("/change-detection")
    def change_detection_page():
        return render_template("index.html", **base_context("change_detection"))

    @app.route("/vulnerability-map")
    def vulnerability_map_page():
        return render_template("vulnerability_map.html", **base_context("vulnerability_map"))

    @app.route("/alerts-verification")
    @app.route("/alerts")
    def alerts_page():
        return render_template("alerts.html", **base_context("alerts"))

    @app.route("/verification")
    def verification_page():
        return render_template("verification.html", **base_context("alerts"))

    # ----------------- REST API ROUTES -----------------

    @app.route("/api/dashboard", methods=["GET"])
    def api_dashboard():
        baselines = get_available_baselines()
        env = get_latest_environment()
        counts = get_alert_counts()
        recent_alerts = list_alerts()[:3]
        return jsonify({
            "kpis": {
                "total_coverage_km2": 67.1,
                "coverage_yoy_pct": 2.4,
                "loss_km2": 2.07,
                "loss_period": "2023-2026 period",
                "gain_km2": 5.16,
                "net_pct": 4.8,
                "protection_pct": 95.1,
                "monitored_km2": 69.4,
                "stable_km2": 61.62,
                "lost_share_pct": 3.0,
                "gained_share_pct": 7.5,
                "stable_share_pct": 89.5,
            },
            "trend": baselines,
            "environment": env,
            "recent_alerts": recent_alerts,
            "alert_counts": counts,
            "map": get_map_payload(mode="live"),
        })

    @app.route("/api/environment/refresh", methods=["POST"])
    def api_environment_refresh():
        env = refresh_live_environment()
        return jsonify({"environment": env})

    @app.route("/api/change-detection", methods=["GET"])
    def api_change_detection():
        start_date = request.args.get("start")
        end_date = request.args.get("end")
        result = analyze_change_period(start_date, end_date)
        result["baselines"] = get_available_baselines()
        result["map"] = get_map_payload(mode="change")
        return jsonify(result)

    @app.route("/api/upload-ndvi", methods=["POST"])
    def api_upload_ndvi():
        if "file" not in request.files:
            return jsonify({"error": "No file selected."}), 400
        uploaded = request.files["file"]
        if not uploaded or not uploaded.filename:
            return jsonify({"error": "Empty filename."}), 400

        safe_name = secure_filename(uploaded.filename)
        ext = Path(safe_name).suffix.lower().lstrip(".")
        if ext not in Config.ALLOWED_EXTENSIONS:
            return jsonify({"error": "Allowed formats: .tif, .tiff, .csv, .json"}), 400

        content = uploaded.read()
        save_path = Path(app.config["UPLOAD_FOLDER"]) / safe_name
        save_path.write_bytes(content)

        result = process_ndvi_upload(safe_name, content)
        if "error" in result:
            return jsonify(result), 400
        return jsonify({"upload": result})

    @app.route("/api/vulnerability", methods=["GET"])
    def api_vulnerability():
        summary = get_vulnerability_summary()
        summary["map"] = get_map_payload(mode="vulnerability")
        return jsonify(summary)

    @app.route("/api/alerts", methods=["GET"])
    def api_alerts():
        status = request.args.get("status", "all")
        severity = request.args.get("severity", "all")
        sector = request.args.get("sector", "all")
        alerts = list_alerts(status=status, severity=severity, sector=sector)
        return jsonify({
            "alerts": alerts,
            "counts": get_alert_counts(),
        })

    @app.route("/api/alerts/<int:alert_id>", methods=["GET"])
    def api_alert_detail(alert_id: int):
        alert = get_alert_by_id(alert_id)
        if not alert:
            return jsonify({"error": "Alert not found."}), 404
        alert["focus_cells"] = get_alert_focus_cells(
            alert["lat"], alert["lng"], is_high_severity=(alert["severity"].lower() == "high")
        )
        return jsonify({"alert": alert})

    @app.route("/api/alerts/<int:alert_id>/verify", methods=["POST"])
    def api_verify_alert(alert_id: int):
        data = request.get_json(silent=True) or {}
        status = data.get("status", "Verified")
        reviewer = data.get("reviewer", "Coastal Analyst")
        comment = data.get("comment")
        try:
            updated = update_alert_status(alert_id, status, reviewer=reviewer, comment=comment)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if not updated:
            return jsonify({"error": "Alert not found."}), 404
        updated["focus_cells"] = get_alert_focus_cells(
            updated["lat"], updated["lng"], is_high_severity=(updated["severity"].lower() == "high")
        )
        return jsonify({"alert": updated, "counts": get_alert_counts()})

    @app.route("/api/alerts/<int:alert_id>/note", methods=["POST"])
    def api_save_note(alert_id: int):
        data = request.get_json(silent=True) or {}
        note_text = data.get("note", "")
        reviewer = data.get("reviewer", "Coastal Analyst")
        updated = save_alert_note(alert_id, note_text, reviewer=reviewer)
        if not updated:
            return jsonify({"error": "Alert not found."}), 404
        return jsonify({"alert": updated, "counts": get_alert_counts()})

    @app.route("/api/alerts/verify-all", methods=["POST"])
    def api_verify_all():
        data = request.get_json(silent=True) or {}
        reviewer = data.get("reviewer", "Coastal Analyst")
        result = verify_all_pending(reviewer=reviewer)
        result["alerts"] = list_alerts()
        return jsonify(result)

    @app.route("/api/reports/export", methods=["GET"])
    def api_export_report():
        fmt = request.args.get("format", "html").lower()
        if fmt == "csv":
            info = generate_csv_report()
        else:
            info = generate_html_report()
        return send_from_directory(
            app.config["REPORTS_FOLDER"],
            info["filename"],
            as_attachment=True,
        )

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
