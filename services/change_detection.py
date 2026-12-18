import json
from datetime import datetime, timezone
import numpy as np
from PIL import Image
from config import Config
from database.db import get_connection
from services.alert_generator import generate_alerts_from_hotspots
from services.satellite_processor import process_observation
from utils.calculations import calculate_percentage_change, pixel_area_km2
from utils.geometry import get_sector_name


def _composite_preview(base_rel_path: str, overlay_rgba: np.ndarray, out_filename: str) -> str:
    """Composite a translucent change layer over the real satellite visual PNG."""
    base_file = Config.BASE_DIR / base_rel_path.lstrip("/")
    if not base_file.exists():
        return base_rel_path
    base_img = Image.open(base_file).convert("RGBA")
    ov_img = Image.fromarray(overlay_rgba, mode="RGBA").resize(base_img.size, Image.NEAREST)
    merged = Image.alpha_composite(base_img, ov_img)
    out_file = Config.THUMBNAILS_DIR / out_filename
    merged.save(out_file)
    return f"/static/maps/thumbnails/{out_filename}"


def detect_changes(earlier_scene: dict, later_scene: dict, width: int = 320, height: int = 512) -> dict:
    earlier = process_observation(earlier_scene, width=width, height=height)
    later = process_observation(later_scene, width=width, height=height)

    both_valid = earlier["valid_mask"] & later["valid_mask"]
    m1 = earlier["mangrove_mask"]
    m2 = later["mangrove_mask"]
    ndvi_diff = later["ndvi"] - earlier["ndvi"]

    loss_mask = both_valid & m1 & (~m2) & ((earlier["ndvi"] - later["ndvi"]) >= 0.08)
    gain_mask = both_valid & (~m1) & m2 & (ndvi_diff >= 0.08)
    stable_mask = both_valid & ((m1 & m2) | (m1 & (~m2) & ~loss_mask))

    px_km2 = pixel_area_km2(Config.THANE_CREEK_BBOX, width, height)
    loss_area = round(float(np.sum(loss_mask)) * px_km2, 2)
    gain_area = round(float(np.sum(gain_mask)) * px_km2, 2)
    stable_area = round(float(np.sum(stable_mask)) * px_km2, 2)
    pct_change = calculate_percentage_change(stable_area + loss_area, gain_area, loss_area)
    ndvi_delta = round(later["ndvi_mean"] - earlier["ndvi_mean"], 4)
    ndmi_delta = round(later["ndmi_mean"] - earlier["ndmi_mean"], 4)

    rgba = np.zeros((height, width, 4), dtype=np.uint8)
    rgba[stable_mask] = [0, 214, 160, 165]
    rgba[loss_mask] = [255, 70, 85, 225]
    rgba[gain_mask] = [34, 216, 117, 215]

    tag = f"{earlier['observation_year']}_{later['observation_year']}_{earlier['product_id'][-9:]}_{later['product_id'][-9:]}"
    out_name = f"change_{tag}.png"
    out_file = Config.PROCESSED_LAYERS_DIR / out_name
    Image.fromarray(rgba, mode="RGBA").save(out_file)
    rel_out = f"/static/maps/processed_layers/{out_name}"

    before_ov = np.zeros((height, width, 4), dtype=np.uint8)
    before_ov[m1] = [0, 214, 160, 75]
    after_ov = np.zeros((height, width, 4), dtype=np.uint8)
    after_ov[loss_mask] = [255, 70, 85, 195]
    after_ov[gain_mask] = [34, 216, 117, 175]

    before_image_path = _composite_preview(earlier["visual_path"], before_ov, f"before_{tag}.png")
    after_image_path = _composite_preview(later["visual_path"], after_ov, f"after_{tag}.png")

    min_lon, min_lat, max_lon, max_lat = Config.THANE_CREEK_BBOX
    hotspots = []
    grid_rows, grid_cols = 12, 8
    row_step, col_step = height // grid_rows, width // grid_cols
    for gy in range(grid_rows):
        for gx in range(grid_cols):
            r0, r1 = gy * row_step, (gy + 1) * row_step
            c0, c1 = gx * col_step, (gx + 1) * col_step
            cell_loss = float(np.sum(loss_mask[r0:r1, c0:c1])) * px_km2
            if cell_loss >= 0.08:
                lon = min_lon + ((gx + 0.5) / grid_cols) * (max_lon - min_lon)
                lat = max_lat - ((gy + 0.5) / grid_rows) * (max_lat - min_lat)
                hotspots.append({
                    "sector": get_sector_name(lon, lat),
                    "lat": round(lat, 5),
                    "lon": round(lon, 5),
                    "lossKm2": round(cell_loss, 2),
                })

    hotspots.sort(key=lambda h: h["lossKm2"], reverse=True)
    top_sector = hotspots[0]["sector"].split("—")[0].strip() if hotspots else "Thane Creek"
    insights = [
        f"Mangrove cover changed by {'+' if pct_change >= 0 else ''}{pct_change}% between {earlier['observation_year']} and {later['observation_year']}.",
        f"Main loss ({hotspots[0]['lossKm2']} km²) is seen in {top_sector}." if hotspots else f"Total loss is {loss_area} km² and gain is {gain_area} km².",
        "Immediate monitoring is recommended in affected coastal zones.",
    ]

    conn = get_connection()
    try:
        e_id = conn.execute(
            "SELECT id FROM satellite_observations WHERE product_id = ?", (earlier["product_id"],)
        ).fetchone()["id"]
        l_id = conn.execute(
            "SELECT id FROM satellite_observations WHERE product_id = ?", (later["product_id"],)
        ).fetchone()["id"]
        conn.execute(
            """
            INSERT INTO change_detection (
                earlier_observation, later_observation, loss_area, gain_area,
                stable_area, percentage_change, ndvi_delta, ndmi_delta,
                output_path, before_image_path, after_image_path,
                sector_summary, insights_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                e_id,
                l_id,
                loss_area,
                gain_area,
                stable_area,
                pct_change,
                ndvi_delta,
                ndmi_delta,
                rel_out,
                before_image_path,
                after_image_path,
                json.dumps(hotspots),
                json.dumps(insights),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    generate_alerts_from_hotspots(earlier, later, hotspots, before_image_path, after_image_path)

    return {
        "earlier_date": earlier["observation_date"],
        "earlier_year": earlier["observation_year"],
        "earlier_product_id": earlier["product_id"],
        "later_date": later["observation_date"],
        "later_year": later["observation_year"],
        "later_product_id": later["product_id"],
        "loss_area": loss_area,
        "gain_area": gain_area,
        "stable_area": stable_area,
        "percentage_change": pct_change,
        "ndvi_delta": ndvi_delta,
        "ndmi_delta": ndmi_delta,
        "output_path": rel_out,
        "before_image_path": before_image_path,
        "after_image_path": after_image_path,
        "insights": insights,
        "sectorHotspots": hotspots,
    }
