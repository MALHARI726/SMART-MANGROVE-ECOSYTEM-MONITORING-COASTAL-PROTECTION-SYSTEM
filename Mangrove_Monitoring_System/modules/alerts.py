import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, Optional

DEFAULT_THRESHOLDS = {
    "loss_pct_high": 3.0,
    "loss_pct_medium": 1.5,
    "vulnerability_high": 67.0,
    "vulnerability_medium": 45.0,
}


def evaluate_alert_severity(
    loss_pct: Optional[float],
    vulnerability_score: Optional[float],
    thresholds: dict = None,
) -> Optional[str]:
    cfg = thresholds or DEFAULT_THRESHOLDS
    if (loss_pct is not None and loss_pct >= cfg["loss_pct_high"]) or (
        vulnerability_score is not None and vulnerability_score >= cfg["vulnerability_high"]
    ):
        return "High"
    if (loss_pct is not None and loss_pct >= cfg["loss_pct_medium"]) or (
        vulnerability_score is not None and vulnerability_score >= cfg["vulnerability_medium"]
    ):
        return "Medium"
    if loss_pct is not None and loss_pct > 0.5:
        return "Low"
    return None


def generate_alerts_from_analysis(
    conn: sqlite3.Connection,
    data_mode: str,
    study_area_id: str,
    thresholds: dict = None,
) -> int:
    latest_sat = conn.execute(
        """
        SELECT * FROM satellite_analyses
        WHERE data_mode = ? AND study_area_id = ?
        ORDER BY processed_at DESC LIMIT 1
        """,
        (data_mode, study_area_id),
    ).fetchone()

    vuln_rows = conn.execute(
        """
        SELECT * FROM vulnerability_assessments
        WHERE data_mode = ? AND study_area_id = ?
        """,
        (data_mode, study_area_id),
    ).fetchall()

    if not latest_sat and not vuln_rows:
        return 0

    sat_loss_pct = None
    if latest_sat and latest_sat["total_area_ha"] > 0:
        sat_loss_pct = (latest_sat["loss_ha"] / latest_sat["total_area_ha"]) * 100.0

    created = 0
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for v in vuln_rows:
        score = v["score"]
        severity = evaluate_alert_severity(sat_loss_pct, score, thresholds)
        if not severity:
            continue

        reason = (
            f"Automated screening: Vulnerability score {score if score is not None else 'N/A'}/100 "
            f"({v['category']}) and satellite loss {f'{sat_loss_pct:.2f}%' if sat_loss_pct is not None else 'N/A'}."
        )
        cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM alerts WHERE data_mode = ?", (data_mode,)
        ).fetchone()["c"]
        prefix = "S2" if data_mode == "LIVE" else "AL"
        code = f"{prefix}-{cnt + 1:03d}"

        cur = conn.execute(
            """
            INSERT OR IGNORE INTO alerts (
                alert_code, data_mode, study_area_id, analysis_id, vulnerability_id,
                location, sector, latitude, longitude, severity, description, reason,
                source_label, classification_label, review_status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, ?)
            """,
            (
                code, data_mode, study_area_id,
                latest_sat["id"] if latest_sat else None,
                v["id"], v["zone_name"], v["sector_code"],
                v["latitude"], v["longitude"], severity,
                f"{severity} priority coastal mangrove screening alert",
                reason, v["source_label"], data_mode, now, now,
            ),
        )
        if cur.rowcount > 0:
            created += 1

    conn.commit()
    return created


def generate_change_detection_alerts(
    conn: sqlite3.Connection,
    analysis_id: int,
    result: Dict[str, Any],
    study_area_id: str = "thane-creek",
) -> int:
    """Automatically creates Pending human-verification alerts when Sentinel-2 change detection
    identifies significant potential vegetation or mangrove loss. Duplicate-safe per analysis & area.
    """
    loss_ha = result.get("potentialLossHa")
    analysed_ha = result.get("analysedAreaHa")
    if loss_ha is None or analysed_ha is None or analysed_ha <= 0:
        return 0

    loss_pct = (float(loss_ha) / float(analysed_ha)) * 100.0
    severity = evaluate_alert_severity(loss_pct, None)
    if not severity and float(loss_ha) >= 5.0:
        severity = "Medium"
    if not severity:
        return 0

    prev_year = result["previousYear"]
    curr_year = result["currentYear"]
    period_label = result.get("periodLabel", result.get("analysisPeriod", ""))
    has_ref = bool(result.get("hasReferenceDataset"))
    loss_features = (result.get("lossPolygons") or {}).get("features") or []

    targets = []
    if loss_features:
        # Take top 3 largest detected loss hotspots
        for idx, feat in enumerate(loss_features[:3], start=1):
            props = feat.get("properties") or {}
            in_ref = bool(props.get("inside_mangrove_reference")) and has_ref
            change_type = "Potential Mangrove Canopy Loss" if in_ref else "Potential Vegetation Loss"
            targets.append(
                {
                    "sector": f"S2-{analysis_id}-Z{idx}",
                    "location": f"Thane Creek Hotspot #{idx} ({'Inside Mangrove Ref' if in_ref else 'Creek Vegetation'})",
                    "lat": float(props.get("latitude", 19.115)),
                    "lng": float(props.get("longitude", 72.985)),
                    "area_ha": float(props.get("area_ha", loss_ha)),
                    "change_type": change_type,
                }
            )
    else:
        targets.append(
            {
                "sector": f"S2-{analysis_id}-AOI",
                "location": "Thane Creek Study Area",
                "lat": 19.115,
                "lng": 72.985,
                "area_ha": float(loss_ha),
                "change_type": "Potential Mangrove Canopy Loss" if has_ref else "Potential Vegetation Loss",
            }
        )

    created = 0
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for t in targets:
        reason = (
            f"Sentinel-2 L2A ({prev_year} vs {curr_year}, {period_label}) detected "
            f"{t['area_ha']:.2f} ha {t['change_type'].lower()} [Analysis #{analysis_id} · Requires Verification]."
        )
        cnt = conn.execute("SELECT COUNT(*) AS c FROM alerts").fetchone()["c"]
        code = f"S2-{cnt + 1:03d}"
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO alerts (
                alert_code, data_mode, study_area_id, analysis_id, vulnerability_id,
                location, sector, latitude, longitude, severity, description, reason,
                source_label, classification_label, review_status, created_at, updated_at
            ) VALUES (?, 'DEMO', ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, 'REQUIRES_VERIFICATION', 'Pending', ?, ?)
            """,
            (
                code,
                study_area_id,
                analysis_id,
                t["location"],
                t["sector"],
                t["lat"],
                t["lng"],
                severity,
                f"{t['change_type']} ({t['area_ha']:.2f} ha · {prev_year}–{curr_year}) — Requires Human Verification",
                reason,
                "Copernicus Sentinel-2 L2A",
                now,
                now,
            ),
        )
        if cur.rowcount > 0:
            created += 1

    conn.commit()
    return created
