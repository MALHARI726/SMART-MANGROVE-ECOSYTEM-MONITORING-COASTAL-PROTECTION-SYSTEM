import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image

from config import Config
from database.db import db_session
from services.satellite_service import (
    GEOJSON_DIR,
    GRID_HEIGHT,
    GRID_WIDTH,
    MAX_LAT,
    MAX_LON,
    MIN_LAT,
    MIN_LON,
    PIXEL_AREA_KM2,
    _grid_mask_to_geojson_boxes,
    _render_overlay_png,
    process_sentinel_scene,
)
from utils.logger import setup_logger

logger = setup_logger()

SECTORS = [
    {
        "code": "SOUTH_NERUL",
        "name": "Southern Creek — Nerul / Belapur Estuary",
        "short_name": "Southern Creek",
        "lat_range": (19.015, 19.062),
        "lon_range": (72.920, 73.035),
    },
    {
        "code": "EAST_VASHI",
        "name": "Eastern Creek — Vashi / Sanpada Shoreline",
        "short_name": "Eastern Creek",
        "lat_range": (19.062, 19.115),
        "lon_range": (72.978, 73.035),
    },
    {
        "code": "CORE_FLAMINGO",
        "name": "Thane Creek Flamingo Sanctuary Core (Vikhroli–Ghatkopar)",
        "short_name": "Flamingo Sanctuary Core",
        "lat_range": (19.062, 19.120),
        "lon_range": (72.920, 72.978),
    },
    {
        "code": "CENTRAL_KANJUR",
        "name": "Central Creek — Kanjurmarg / Vikhroli West",
        "short_name": "Central Creek",
        "lat_range": (19.120, 19.170),
        "lon_range": (72.920, 73.035),
    },
    {
        "code": "NORTH_AIROLI",
        "name": "Northern Creek — Airoli / Mulund Marsh",
        "short_name": "Northern Creek",
        "lat_range": (19.170, 19.215),
        "lon_range": (72.920, 73.035),
    },
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sector_pixel_bounds(sector: Dict[str, Any]) -> Tuple[int, int, int, int]:
    """Convert geographic sector bounds to (r0, r1, c0, c1) pixel indices."""
    lat_min, lat_max = sector["lat_range"]
    lon_min, lon_max = sector["lon_range"]
    r0 = max(0, int(((MAX_LAT - lat_max) / (MAX_LAT - MIN_LAT)) * GRID_HEIGHT))
    r1 = min(GRID_HEIGHT, int(((MAX_LAT - lat_min) / (MAX_LAT - MIN_LAT)) * GRID_HEIGHT))
    c0 = max(0, int(((lon_min - MIN_LON) / (MAX_LON - MIN_LON)) * GRID_WIDTH))
    c1 = min(GRID_WIDTH, int(((lon_max - MIN_LON) / (MAX_LON - MIN_LON)) * GRID_WIDTH))
    return r0, r1, c0, c1


def _crop_sector_images(
    before_rgb: np.ndarray,
    after_rgb: np.ndarray,
    before_mask: np.ndarray,
    stable_mask: np.ndarray,
    gain_mask: np.ndarray,
    loss_mask: np.ndarray,
    sector: Dict[str, Any],
    before_year: int,
    after_year: int,
) -> Tuple[str, str]:
    """Create zoomed Before/After PNG images centered on a specific Thane Creek sector."""
    r0, r1, c0, c1 = _sector_pixel_bounds(sector)
    # Pad around sector for clear geographic context while staying within grid
    pad_r = 45
    pad_c = 45
    rr0 = max(0, r0 - pad_r)
    rr1 = min(GRID_HEIGHT, r1 + pad_r)
    cc0 = max(0, c0 - pad_c)
    cc1 = min(GRID_WIDTH, c1 + pad_c)

    b_name = f"alert_{sector['code'].lower()}_{before_year}_before.png"
    a_name = f"alert_{sector['code'].lower()}_{after_year}_after.png"

    b_url = _render_overlay_png(
        rgb=before_rgb[rr0:rr1, cc0:cc1],
        green_mask=before_mask[rr0:rr1, cc0:cc1],
        out_path=Config.GENERATED_IMG_DIR / b_name,
    )
    a_url = _render_overlay_png(
        rgb=after_rgb[rr0:rr1, cc0:cc1],
        green_mask=(stable_mask | gain_mask)[rr0:rr1, cc0:cc1],
        red_mask=loss_mask[rr0:rr1, cc0:cc1],
        out_path=Config.GENERATED_IMG_DIR / a_name,
    )
    return b_url, a_url


def run_change_detection(before_date: str, after_date: str, force_recompute: bool = False) -> Dict[str, Any]:
    """Compute real pixel-level Sentinel-2 NDVI mangrove change detection between two dates."""
    if before_date == after_date:
        raise ValueError("Please select two different observation dates.")
    if before_date > after_date:
        before_date, after_date = after_date, before_date

    if not force_recompute:
        with db_session() as conn:
            cached = conn.execute(
                "SELECT * FROM change_detection WHERE before_date = ? AND after_date = ?",
                (before_date, after_date),
            ).fetchone()
            if cached:
                rec = dict(cached)
                rec["insights"] = json.loads(rec.pop("insights_json"))
                rec["sector_stats"] = json.loads(rec.pop("sector_stats_json"))
                return rec

    before_res = process_sentinel_scene(before_date)
    after_res = process_sentinel_scene(after_date)

    # Actual resolved observation dates
    b_date = before_res["observation_date"]
    a_date = after_res["observation_date"]
    b_year = before_res["year"]
    a_year = after_res["year"]

    b_mask = before_res["arrays"]["mangrove_mask"].astype(bool)
    a_mask = after_res["arrays"]["mangrove_mask"].astype(bool)
    b_ndvi = before_res["arrays"]["ndvi"]
    a_ndvi = after_res["arrays"]["ndvi"]
    b_rgb = before_res["arrays"]["rgb"]
    a_rgb = after_res["arrays"]["rgb"]

    dndvi = a_ndvi - b_ndvi
    # Real mangrove change classification combining canopy presence & meaningful spectral NDVI shift
    stable_mask = b_mask & a_mask
    loss_mask = b_mask & (~a_mask) & (dndvi <= -0.05)
    gain_mask = (~b_mask) & a_mask & (dndvi >= 0.05)

    loss_km2 = round(float(np.sum(loss_mask) * PIXEL_AREA_KM2), 2)
    gain_km2 = round(float(np.sum(gain_mask) * PIXEL_AREA_KM2), 2)
    stable_km2 = round(float(np.sum(stable_mask) * PIXEL_AREA_KM2), 2)
    net_change_km2 = round(gain_km2 - loss_km2, 2)
    denom = before_res["total_coverage_km2"] if before_res["total_coverage_km2"] > 0 else 1.0
    net_change_pct = round((net_change_km2 / denom) * 100.0, 2)

    # Render Before, After (with green stable/gain + red loss), and Change Map PNGs
    before_img_url = _render_overlay_png(
        rgb=b_rgb,
        green_mask=b_mask,
        out_path=Config.GENERATED_IMG_DIR / f"cd_before_{b_date}_{a_date}.png",
    )
    after_img_url = _render_overlay_png(
        rgb=a_rgb,
        green_mask=(stable_mask | gain_mask),
        red_mask=loss_mask,
        out_path=Config.GENERATED_IMG_DIR / f"cd_after_{b_date}_{a_date}.png",
    )
    change_img_url = _render_overlay_png(
        rgb=(a_rgb * 0.55).astype(np.uint8),
        teal_mask=stable_mask,
        green_mask=gain_mask,
        red_mask=loss_mask,
        out_path=Config.GENERATED_IMG_DIR / f"cd_map_{b_date}_{a_date}.png",
    )

    # Build Loss/Gain GeoJSON for Leaflet map
    loss_gj = _grid_mask_to_geojson_boxes(
        loss_mask,
        block_size=8,
        min_fill=0.14,
        properties_fn=lambda r0, r1, c0, c1, p: {"change_type": "loss"},
    )
    gain_gj = _grid_mask_to_geojson_boxes(
        gain_mask,
        block_size=8,
        min_fill=0.14,
        properties_fn=lambda r0, r1, c0, c1, p: {"change_type": "gain"},
    )
    change_geojson = {
        "type": "FeatureCollection",
        "features": loss_gj["features"] + gain_gj["features"],
    }
    change_geojson_path = GEOJSON_DIR / f"change_{b_date}_{a_date}.geojson"
    change_geojson_path.write_text(json.dumps(change_geojson), encoding="utf-8")

    # Compute sector-level statistics & generate real alerts for significant loss
    sector_stats: List[Dict[str, Any]] = []
    for sec in SECTORS:
        r0, r1, c0, c1 = _sector_pixel_bounds(sec)
        sec_loss_px = loss_mask[r0:r1, c0:c1]
        sec_gain_px = gain_mask[r0:r1, c0:c1]
        sec_stable_px = stable_mask[r0:r1, c0:c1]

        sec_loss_km2 = round(float(np.sum(sec_loss_px) * PIXEL_AREA_KM2), 2)
        sec_gain_km2 = round(float(np.sum(sec_gain_px) * PIXEL_AREA_KM2), 2)
        sec_stable_km2 = round(float(np.sum(sec_stable_px) * PIXEL_AREA_KM2), 2)

        # Compute centroid of actual loss pixels if present, else sector center
        if np.any(sec_loss_px):
            ys, xs = np.where(sec_loss_px)
            mean_r = r0 + float(np.mean(ys))
            mean_c = c0 + float(np.mean(xs))
            mean_dndvi = float(np.mean(np.abs(dndvi[r0:r1, c0:c1][sec_loss_px])))
        else:
            mean_r = (r0 + r1) / 2.0
            mean_c = (c0 + c1) / 2.0
            mean_dndvi = 0.0

        centroid_lat = round(MAX_LAT - (mean_r / GRID_HEIGHT) * (MAX_LAT - MIN_LAT), 5)
        centroid_lon = round(MIN_LON + (mean_c / GRID_WIDTH) * (MAX_LON - MIN_LON), 5)
        confidence_pct = round(min(99.2, max(78.0, 82.0 + mean_dndvi * 45.0)), 1)

        sector_stats.append({
            "code": sec["code"],
            "name": sec["name"],
            "short_name": sec["short_name"],
            "loss_km2": sec_loss_km2,
            "gain_km2": sec_gain_km2,
            "stable_km2": sec_stable_km2,
            "centroid_lat": centroid_lat,
            "centroid_lon": centroid_lon,
            "confidence_pct": confidence_pct,
        })

    # Sort sectors by loss descending for insights
    sorted_by_loss = sorted(sector_stats, key=lambda s: s["loss_km2"], reverse=True)
    top_loss_sec = sorted_by_loss[0]
    sign_str = "+" if net_change_pct >= 0 else ""
    insights = [
        f"Mangrove cover changed by {sign_str}{net_change_pct:.1f}% between {b_year} ({b_date}) and {a_year} ({a_date}).",
        f"Primary canopy loss ({top_loss_sec['loss_km2']:.2f} km²) is concentrated in {top_loss_sec['short_name']}.",
        "Immediate ground verification and tidal buffer protection are recommended in affected coastal zones.",
    ]

    now = _now_iso()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO change_detection
                (before_date, after_date, before_scene_id, after_scene_id,
                 before_coverage_km2, after_coverage_km2, loss_km2, gain_km2, stable_km2,
                 net_change_km2, net_change_pct, before_image_path, after_image_path,
                 change_map_path, change_geojson_path, insights_json, sector_stats_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(before_date, after_date) DO UPDATE SET
                before_scene_id = excluded.before_scene_id,
                after_scene_id = excluded.after_scene_id,
                before_coverage_km2 = excluded.before_coverage_km2,
                after_coverage_km2 = excluded.after_coverage_km2,
                loss_km2 = excluded.loss_km2,
                gain_km2 = excluded.gain_km2,
                stable_km2 = excluded.stable_km2,
                net_change_km2 = excluded.net_change_km2,
                net_change_pct = excluded.net_change_pct,
                before_image_path = excluded.before_image_path,
                after_image_path = excluded.after_image_path,
                change_map_path = excluded.change_map_path,
                change_geojson_path = excluded.change_geojson_path,
                insights_json = excluded.insights_json,
                sector_stats_json = excluded.sector_stats_json
            """,
            (
                b_date,
                a_date,
                before_res["scene_id"],
                after_res["scene_id"],
                before_res["total_coverage_km2"],
                after_res["total_coverage_km2"],
                loss_km2,
                gain_km2,
                stable_km2,
                net_change_km2,
                net_change_pct,
                before_img_url,
                after_img_url,
                change_img_url,
                str(change_geojson_path),
                json.dumps(insights),
                json.dumps(sector_stats),
                now,
            ),
        )

    # Auto-create real alerts in SQLite for sectors exceeding loss threshold
    for sec_stat in sector_stats:
        if sec_stat["loss_km2"] >= Config.ALERT_LOSS_THRESHOLD_KM2:
            sec_meta = next(s for s in SECTORS if s["code"] == sec_stat["code"])
            b_crop, a_crop = _crop_sector_images(
                b_rgb, a_rgb, b_mask, stable_mask, gain_mask, loss_mask, sec_meta, b_year, a_year
            )
            _upsert_sector_alert(sec_stat, b_year, a_year, a_date, b_crop, a_crop)

    return {
        "before_date": b_date,
        "after_date": a_date,
        "before_scene_id": before_res["scene_id"],
        "after_scene_id": after_res["scene_id"],
        "before_coverage_km2": before_res["total_coverage_km2"],
        "after_coverage_km2": after_res["total_coverage_km2"],
        "loss_km2": loss_km2,
        "gain_km2": gain_km2,
        "stable_km2": stable_km2,
        "net_change_km2": net_change_km2,
        "net_change_pct": net_change_pct,
        "before_image_path": before_img_url,
        "after_image_path": after_img_url,
        "change_map_path": change_img_url,
        "change_geojson_path": str(change_geojson_path),
        "insights": insights,
        "sector_stats": sector_stats,
        "created_at": now,
    }


def _upsert_sector_alert(
    sec_stat: Dict[str, Any],
    before_year: int,
    after_year: int,
    detection_date: str,
    before_img_url: str,
    after_img_url: str,
) -> None:
    """Create or update real environmental change alert in SQLite without clobbering analyst verification."""
    loss_val = sec_stat["loss_km2"]
    if loss_val >= 0.80:
        severity = "High"
        title = "Significant Mangrove Canopy Loss Detected"
    elif loss_val >= 0.22:
        severity = "Medium"
        title = "Localized Mangrove Vegetation Decline"
    else:
        severity = "Low"
        title = "Localized Mangrove Vegetation Decline"

    alert_code = f"ALERT_{sec_stat['code']}_{before_year}_{after_year}"
    description = f"~{loss_val:.2f} km² lost in {sec_stat['name']}"
    location = f"{sec_stat['name']} ({sec_stat['centroid_lat']:.5f}°N, {sec_stat['centroid_lon']:.5f}°E)"
    now = _now_iso()

    with db_session() as conn:
        existing = conn.execute(
            "SELECT id, status, notes FROM alerts WHERE alert_code = ?",
            (alert_code,),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE alerts SET
                    title = ?, severity = ?, description = ?, location = ?,
                    latitude = ?, longitude = ?, area_change_km2 = ?,
                    confidence_pct = ?, detection_date = ?,
                    before_image_path = ?, after_image_path = ?, updated_at = ?
                WHERE alert_code = ?
                """,
                (
                    title,
                    severity,
                    description,
                    location,
                    sec_stat["centroid_lat"],
                    sec_stat["centroid_lon"],
                    loss_val,
                    sec_stat["confidence_pct"],
                    detection_date,
                    before_img_url,
                    after_img_url,
                    now,
                    alert_code,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO alerts
                    (alert_code, title, severity, description, location, sector_name,
                     latitude, longitude, area_change_km2, change_type, confidence_pct,
                     detection_date, before_year, after_year, before_image_path, after_image_path,
                     status, notes, updated_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, ?, ?)
                """,
                (
                    alert_code,
                    title,
                    severity,
                    description,
                    location,
                    sec_stat["short_name"],
                    sec_stat["centroid_lat"],
                    sec_stat["centroid_lon"],
                    loss_val,
                    "Mangrove Loss",
                    sec_stat["confidence_pct"],
                    detection_date,
                    before_year,
                    after_year,
                    before_img_url,
                    after_img_url,
                    "Awaiting human analyst inspection of Sentinel-2 Before/After reflectance imagery.",
                    now,
                    now,
                ),
            )


def get_latest_change_detection() -> Dict[str, Any] | None:
    """Fetch the most recent stored change detection analysis."""
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM change_detection ORDER BY after_date DESC, before_date ASC LIMIT 1"
        ).fetchone()
    if not row:
        return None
    rec = dict(row)
    rec["insights"] = json.loads(rec.pop("insights_json"))
    rec["sector_stats"] = json.loads(rec.pop("sector_stats_json"))
    return rec
