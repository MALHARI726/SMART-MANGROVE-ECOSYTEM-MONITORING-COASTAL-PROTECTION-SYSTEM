import json
from pathlib import Path
from flask import Blueprint, jsonify, request

from config import Config
from services.alert_service import (
    get_alert_detail,
    list_alerts,
    update_alert_note,
    verify_alert,
    verify_all_pending,
)
from services.change_detection_service import get_latest_change_detection, run_change_detection
from services.environment_service import (
    check_and_record_datasets,
    fetch_live_coastal_conditions,
    get_dataset_metadata,
)
from services.satellite_service import (
    GEOJSON_DIR,
    get_available_observations,
    get_coverage_timeseries,
)
from services.vulnerability_service import get_latest_vulnerability
from utils.logger import setup_logger
from utils.validators import (
    VALID_ALERT_FILTERS,
    validate_date_str,
    validate_note_payload,
    validate_verification_payload,
)

logger = setup_logger()
api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "study_area": Config.STUDY_AREA_NAME})


@api_bp.route("/dashboard", methods=["GET"])
def dashboard_data():
    try:
        timeseries = get_coverage_timeseries()
        latest_cd = get_latest_change_detection()
        vuln = get_latest_vulnerability()
        coastal = fetch_live_coastal_conditions(force_refresh=request.args.get("refresh") == "1")
        recent_alerts = list_alerts("all", limit=3)
        datasets = get_dataset_metadata()

        latest_coverage = timeseries[-1]["total_coverage_km2"] if timeseries else None
        prev_coverage = timeseries[-2]["total_coverage_km2"] if len(timeseries) >= 2 else None
        latest_date = timeseries[-1]["observation_date"] if timeseries else None
        coverage_yoy_pct = (
            round(((latest_coverage - prev_coverage) / prev_coverage) * 100.0, 2)
            if (latest_coverage is not None and prev_coverage and prev_coverage > 0)
            else None
        )
        coastal_protection_pct = (
            round(max(0.0, min(100.0, 100.0 - float(vuln["high_risk_pct"]))), 1)
            if vuln and vuln.get("high_risk_pct") is not None
            else None
        )

        # Real donut shares across loss + gain + stable from latest change detection
        loss_val = float(latest_cd["loss_km2"]) if latest_cd else 0.0
        gain_val = float(latest_cd["gain_km2"]) if latest_cd else 0.0
        stable_val = float(latest_cd["stable_km2"]) if latest_cd else 0.0
        total_donut = (loss_val + gain_val + stable_val) or 1.0

        return jsonify({
            "study_area": Config.STUDY_AREA_NAME,
            "kpis": {
                "total_coverage_km2": latest_coverage,
                "coverage_yoy_pct": coverage_yoy_pct,
                "latest_date": latest_date,
                "loss_km2": latest_cd["loss_km2"] if latest_cd else None,
                "gain_km2": latest_cd["gain_km2"] if latest_cd else None,
                "stable_km2": latest_cd["stable_km2"] if latest_cd else None,
                "loss_share_pct": round((loss_val / total_donut) * 100.0, 1) if latest_cd else None,
                "gain_share_pct": round((gain_val / total_donut) * 100.0, 1) if latest_cd else None,
                "stable_share_pct": round((stable_val / total_donut) * 100.0, 1) if latest_cd else None,
                "net_change_pct": latest_cd["net_change_pct"] if latest_cd else None,
                "before_date": latest_cd["before_date"] if latest_cd else None,
                "after_date": latest_cd["after_date"] if latest_cd else None,
                "before_year": latest_cd["before_date"][:4] if latest_cd else None,
                "after_year": latest_cd["after_date"][:4] if latest_cd else None,
                "period_label": (
                    f"{latest_cd['before_date']} to {latest_cd['after_date']}" if latest_cd else "Data Unavailable"
                ),
                "high_vulnerability_km2": vuln["high_risk_km2"] if vuln else None,
                "total_monitored_km2": vuln["total_area_km2"] if vuln else None,
                "coastal_protection_pct": coastal_protection_pct,
            },
            "change_summary": latest_cd,
            "coastal_conditions": coastal,
            "coverage_timeseries": timeseries,
            "recent_alerts": recent_alerts,
            "recommendations": vuln["recommendations"] if vuln else [],
            "datasets": datasets,
        })
    except Exception as exc:
        logger.exception("Dashboard API error: %s", exc)
        return jsonify({"error": "Failed to load dashboard metrics."}), 500


@api_bp.route("/geojson/<layer_key>", methods=["GET"])
def get_geojson_layer(layer_key: str):
    """Serve real derived GeoJSON layers for Leaflet maps with strict path confinement."""
    allowed_map = {
        "boundary": GEOJSON_DIR / "thane_creek_boundary.geojson",
        "vulnerability": GEOJSON_DIR / "vulnerability_grid.geojson",
    }

    target_path: Path | None = None
    if layer_key in allowed_map:
        target_path = allowed_map[layer_key]
    elif layer_key == "extent":
        requested_date = request.args.get("date")
        if requested_date:
            ok_d, err_d = validate_date_str(requested_date)
            if not ok_d:
                return jsonify({"error": err_d}), 400
            target_path = GEOJSON_DIR / f"extent_{requested_date}.geojson"
        else:
            timeseries = get_coverage_timeseries()
            if timeseries:
                latest_date = timeseries[-1]["observation_date"]
                target_path = GEOJSON_DIR / f"extent_{latest_date}.geojson"
    elif layer_key == "change":
        cd = get_latest_change_detection()
        if cd and cd.get("change_geojson_path"):
            target_path = Path(cd["change_geojson_path"])
    else:
        return jsonify({"error": "Unknown map layer."}), 404

    if not target_path:
        return jsonify({"type": "FeatureCollection", "features": []})

    resolved = target_path.resolve()
    base_resolved = GEOJSON_DIR.resolve()
    if not str(resolved).startswith(str(base_resolved) + "/") and resolved != base_resolved:
        return jsonify({"error": "Access denied."}), 403

    if not resolved.exists():
        return jsonify({"type": "FeatureCollection", "features": []})

    return jsonify(json.loads(resolved.read_text(encoding="utf-8")))


@api_bp.route("/observations", methods=["GET"])
def observations():
    return jsonify({"observations": get_available_observations()})


def _enrich_change_detection(cd: dict) -> dict:
    """Attach real SQLite coverage trend window and priority restoration sectors."""
    timeseries = get_coverage_timeseries()
    b_year = int(cd["before_date"][:4])
    a_year = int(cd["after_date"][:4])
    trend_series = [r for r in timeseries if b_year <= int(r["year"]) <= a_year]
    if not trend_series:
        trend_series = timeseries

    sectors = sorted(
        cd.get("sector_stats") or [],
        key=lambda s: float(s.get("loss_km2") or 0.0),
        reverse=True,
    )
    restoration_plan = []
    for s in sectors:
        loss = float(s.get("loss_km2") or 0.0)
        priority = "High" if loss >= 0.80 else "Medium" if loss >= 0.22 else "Low"
        action = (
            "Immediate shoreline stabilization and native mangrove replanting"
            if priority == "High"
            else "Buffer protection and periodic canopy monitoring"
            if priority == "Medium"
            else "Maintain sanctuary protection and baseline tracking"
        )
        restoration_plan.append({
            "sector_name": s.get("name"),
            "short_name": s.get("short_name"),
            "loss_km2": loss,
            "gain_km2": float(s.get("gain_km2") or 0.0),
            "priority": priority,
            "action": action,
            "latitude": s.get("centroid_lat"),
            "longitude": s.get("centroid_lon"),
        })

    cd["trend_series"] = trend_series
    cd["restoration_plan"] = restoration_plan
    return cd


@api_bp.route("/change-detection", methods=["GET"])
def get_change_detection():
    before_date = request.args.get("before_date")
    after_date = request.args.get("after_date")
    if before_date and after_date:
        ok_b, err_b = validate_date_str(before_date)
        ok_a, err_a = validate_date_str(after_date)
        if not ok_b or not ok_a:
            return jsonify({"error": err_b or err_a}), 400
        try:
            res = run_change_detection(before_date, after_date)
            return jsonify(_enrich_change_detection(res))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            logger.exception("Change detection failed: %s", exc)
            return jsonify({"error": "Change detection processing failed."}), 500

    latest = get_latest_change_detection()
    if not latest:
        return jsonify({"error": "No change detection analysis available yet."}), 404
    return jsonify(_enrich_change_detection(latest))


@api_bp.route("/change-detection/analyze", methods=["POST"])
def analyze_change_detection():
    payload = request.get_json(silent=True) or {}
    before_date = payload.get("before_date", "")
    after_date = payload.get("after_date", "")
    force = bool(payload.get("force", False))

    ok_b, err_b = validate_date_str(before_date)
    ok_a, err_a = validate_date_str(after_date)
    if not ok_b or not ok_a:
        return jsonify({"error": err_b or err_a}), 400

    try:
        result = run_change_detection(before_date, after_date, force_recompute=force)
        return jsonify(_enrich_change_detection(result))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.exception("Analyze change detection failed: %s", exc)
        return jsonify({"error": "Failed to process Sentinel-2 imagery for selected dates."}), 500


@api_bp.route("/vulnerability", methods=["GET"])
def vulnerability_data():
    vuln = get_latest_vulnerability()
    if not vuln:
        return jsonify({"error": "Vulnerability analysis unavailable."}), 404

    # Derive real spatial vulnerability insights from the GeoJSON grid
    high_km2 = float(vuln.get("high_risk_km2") or 0.0)
    high_pct = float(vuln.get("high_risk_pct") or 0.0)
    top_zone_label = "Thane Creek edges"
    grid_path = GEOJSON_DIR / "vulnerability_grid.geojson"
    if grid_path.exists():
        gj = json.loads(grid_path.read_text(encoding="utf-8"))
        zone_totals = {"Northern Creek": 0.0, "Central Creek": 0.0, "Southern Creek": 0.0}
        for feat in gj.get("features", []):
            p = feat.get("properties") or {}
            if p.get("risk_level") != "High":
                continue
            coords = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
            if not coords:
                continue
            mid_lat = sum(c[1] for c in coords[:-1]) / max(1, len(coords) - 1)
            area = float(p.get("area_km2") or 0.0)
            if mid_lat >= 19.15:
                zone_totals["Northern Creek"] += area
            elif mid_lat >= 19.08:
                zone_totals["Central Creek"] += area
            else:
                zone_totals["Southern Creek"] += area
        top_zone, top_area = max(zone_totals.items(), key=lambda kv: kv[1])
        if top_area > 0:
            top_zone_label = f"{top_zone} ({top_area:.2f} km² high-risk)"

    vuln["insights"] = [
        f"{high_km2:.2f} km² ({high_pct:.1f}%) of monitored mangroves are in high-risk zones.",
        f"{top_zone_label} shows the highest concentration of vulnerability.",
        "Focus on monitoring and rapid response inside highlighted red zones.",
    ]
    return jsonify(vuln)


@api_bp.route("/alerts", methods=["GET"])
def alerts_list():
    filter_by = request.args.get("filter", "all")
    if filter_by not in VALID_ALERT_FILTERS:
        return jsonify({"error": "Invalid alert filter."}), 400
    items = list_alerts(filter_by)
    return jsonify({"alerts": items})


@api_bp.route("/alerts/<int:alert_id>", methods=["GET"])
def alert_detail(alert_id: int):
    item = get_alert_detail(alert_id)
    if not item:
        return jsonify({"error": "Alert not found."}), 404
    return jsonify(item)


@api_bp.route("/alerts/<int:alert_id>/verify", methods=["POST"])
def alert_verify(alert_id: int):
    payload = request.get_json(silent=True)
    ok, err = validate_verification_payload(payload)
    if not ok:
        return jsonify({"error": err}), 400

    updated = verify_alert(alert_id, payload["status"], payload.get("notes", ""))
    if not updated:
        return jsonify({"error": "Alert not found."}), 404
    return jsonify({"alert": updated})


@api_bp.route("/alerts/<int:alert_id>/note", methods=["POST"])
def alert_note(alert_id: int):
    payload = request.get_json(silent=True)
    ok, err = validate_note_payload(payload)
    if not ok:
        return jsonify({"error": err}), 400

    updated = update_alert_note(alert_id, payload["notes"])
    if not updated:
        return jsonify({"error": "Alert not found."}), 404
    return jsonify({"alert": updated})


@api_bp.route("/alerts/verify-all", methods=["POST"])
def alerts_verify_all():
    count = verify_all_pending()
    return jsonify({"verified_count": count, "alerts": list_alerts("all")})


@api_bp.route("/datasets/refresh", methods=["POST"])
def refresh_datasets():
    records = check_and_record_datasets()
    coastal = fetch_live_coastal_conditions(force_refresh=True)
    return jsonify({"datasets": records, "coastal_conditions": coastal})
