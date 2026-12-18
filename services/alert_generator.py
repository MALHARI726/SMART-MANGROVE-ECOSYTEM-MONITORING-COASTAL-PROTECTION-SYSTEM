from datetime import datetime, timezone
import re
from database.db import get_connection


def generate_alerts_from_hotspots(
    earlier: dict,
    later: dict,
    hotspots: list[dict],
    before_image_path: str | None = None,
    after_image_path: str | None = None,
) -> int:
    """Create alerts strictly from verified raster change-detection hotspots."""
    created = 0
    confidence = round(min(98.5, max(78.0, (earlier.get("valid_ratio", 90.0) + later.get("valid_ratio", 90.0)) / 2.0)), 1)
    before_img = before_image_path or earlier.get("visual_path")
    after_img = after_image_path or later.get("visual_path")
    now_iso = datetime.now(timezone.utc).isoformat()
    related_ds = f"Sentinel-2 L2A ({earlier['observation_date']} vs {later['observation_date']})"

    conn = get_connection()
    try:
        for h in hotspots:
            loss_km2 = h.get("lossKm2", h.get("loss_km2", 0.0))
            if loss_km2 < 0.08:
                continue
            severity = "High" if loss_km2 >= 0.45 else ("Medium" if loss_km2 >= 0.20 else "Low")
            title = "Significant Mangrove Canopy Loss Detected" if severity == "High" else "Localized Mangrove Vegetation Decline"
            sector_short = h["sector"].split("—")[0].strip()
            desc = f"~{loss_km2:.2f} km² lost in {sector_short}."
            evidence_ref = f"{later['product_id']} ({h['lat']}°N, {h['lon']}°E)"
            slug = re.sub(r"[^A-Z0-9]", "", sector_short.upper())[:12]
            alert_code = f"TC-LOSS-{earlier['observation_year']}-{later['observation_year']}-{slug}"

            existing = conn.execute(
                "SELECT id FROM alerts WHERE alert_code = ? OR evidence_reference = ?",
                (alert_code, evidence_ref),
            ).fetchone()
            if existing:
                continue

            cur = conn.execute(
                """
                INSERT INTO alerts (
                    alert_code, title, description, severity, location, latitude, longitude,
                    area_change_km2, change_type, model_confidence, detection_date,
                    related_dataset, evidence_reference, before_image_path, after_image_path,
                    status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Mangrove Loss', ?, ?, ?, ?, ?, ?, 'Pending', ?)
                """,
                (
                    alert_code,
                    title,
                    desc,
                    severity,
                    h["sector"],
                    h.get("lat"),
                    h.get("lon"),
                    loss_km2,
                    confidence,
                    later["observation_date"],
                    related_ds,
                    evidence_ref,
                    before_img,
                    after_img,
                    now_iso,
                ),
            )
            conn.execute(
                """
                INSERT INTO verification (alert_id, verification_status, notes, analyst_name, verified_at)
                VALUES (?, 'Pending', 'Awaiting analyst review.', 'GIS Verification Analyst', ?)
                """,
                (cur.lastrowid, now_iso),
            )
            created += 1
        conn.commit()
    finally:
        conn.close()
    return created
