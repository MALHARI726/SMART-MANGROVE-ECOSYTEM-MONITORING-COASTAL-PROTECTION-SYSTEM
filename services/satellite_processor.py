from datetime import datetime, timezone
import json
from pathlib import Path
import numpy as np
from PIL import Image
import rasterio
import requests
from config import Config
from database.db import get_connection
from services.mangrove_classifier import classify_mangroves
from services.vegetation_index import compute_indices
from services.worldcover_service import download_worldcover_raster
from utils.calculations import pixel_area_km2
from utils.raster_utils import build_scl_cloud_mask


def download_sentinel2_crop(product_id: str, width: int = 320, height: int = 512) -> tuple[Path, Path]:
    Config.ensure_directories()
    bbox_str = ",".join(str(x) for x in Config.THANE_CREEK_BBOX)
    tif_path = Config.SATELLITE_DIR / f"{product_id}.tif"
    vis_path = Config.THUMBNAILS_DIR / f"{product_id}_visual.png"

    if not tif_path.exists():
        tif_url = (
            f"{Config.PLANETARY_COMPUTER_DATA_URL}/item/crop/{bbox_str}.tif"
            f"?collection=sentinel-2-l2a&item={product_id}&assets=B04&assets=B08&assets=B11&assets=SCL"
            f"&width={width}&height={height}"
        )
        r = requests.get(tif_url, timeout=35)
        r.raise_for_status()
        tif_path.write_bytes(r.content)

    if not vis_path.exists():
        vis_url = (
            f"{Config.PLANETARY_COMPUTER_DATA_URL}/item/crop/{bbox_str}.png"
            f"?collection=sentinel-2-l2a&item={product_id}&assets=visual&width={width}&height={height}"
        )
        vr = requests.get(vis_url, timeout=25)
        if vr.ok:
            vis_path.write_bytes(vr.content)

    return tif_path, vis_path


def _ensure_visual_thumbnail(vis_path: Path, b04: np.ndarray, b08: np.ndarray, b11: np.ndarray) -> str:
    if not vis_path.exists():
        r = np.clip((b11.astype(np.float32) / 3500.0) * 255.0, 0, 255).astype(np.uint8)
        g = np.clip((b08.astype(np.float32) / 4000.0) * 255.0, 0, 255).astype(np.uint8)
        b = np.clip((b04.astype(np.float32) / 2500.0) * 255.0, 0, 255).astype(np.uint8)
        rgb = np.stack([r, g, b], axis=-1)
        Image.fromarray(rgb, mode="RGB").save(vis_path)
    return f"/static/maps/thumbnails/{vis_path.name}"


def process_observation(scene: dict, width: int = 320, height: int = 512) -> dict:
    _, worldcover = download_worldcover_raster(width=width, height=height)
    tif_path, vis_path = download_sentinel2_crop(scene["product_id"], width=width, height=height)

    with rasterio.open(tif_path) as src:
        b04 = src.read(1)
        b08 = src.read(2)
        b11 = src.read(3)
        scl = src.read(4)

    rel_vis = _ensure_visual_thumbnail(vis_path, b04, b08, b11)
    valid_mask = build_scl_cloud_mask(scl) & ((b04 > 0) | (b08 > 0))
    ndvi, ndmi = compute_indices(b04, b08, b11, scene["observation_date"])
    mangrove_mask = classify_mangroves(ndvi, ndmi, scl, valid_mask, worldcover)

    px_km2 = pixel_area_km2(Config.THANE_CREEK_BBOX, width, height)
    mangrove_pixels = int(np.sum(mangrove_mask))
    total_area = round(mangrove_pixels * px_km2, 2)
    ndvi_mean = round(float(np.mean(ndvi[mangrove_mask])) if mangrove_pixels > 0 else 0.0, 4)
    ndmi_mean = round(float(np.mean(ndmi[mangrove_mask])) if mangrove_pixels > 0 else 0.0, 4)
    valid_ratio = round(float(np.mean(valid_mask)) * 100.0, 1)
    obs_year = int(scene.get("observation_year") or scene.get("year") or int(scene["observation_date"][:4]))
    now_iso = datetime.now(timezone.utc).isoformat()
    rel_tif = f"data/satellite/{tif_path.name}"

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO satellite_observations (
                observation_date, observation_year, product_id, platform,
                cloud_percentage, image_path, visual_path, bbox,
                processing_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Processed', ?)
            ON CONFLICT(product_id) DO UPDATE SET
                observation_year = excluded.observation_year,
                cloud_percentage = excluded.cloud_percentage,
                image_path = excluded.image_path,
                visual_path = excluded.visual_path,
                processing_status = 'Processed'
            """,
            (
                scene["observation_date"],
                obs_year,
                scene["product_id"],
                scene.get("platform", "Sentinel-2"),
                float(scene.get("cloud_percentage") or 0.0),
                rel_tif,
                rel_vis,
                json.dumps(list(Config.THANE_CREEK_BBOX)),
                now_iso,
            ),
        )
        obs_row = conn.execute(
            "SELECT id FROM satellite_observations WHERE product_id = ?", (scene["product_id"],)
        ).fetchone()
        conn.execute(
            """
            INSERT INTO mangrove_analysis (
                observation_id, total_area, ndvi_mean, ndmi_mean,
                valid_pixel_ratio, baseline_source, created_at
            ) VALUES (?, ?, ?, ?, ?, 'ESA WorldCover 10m + Sentinel-2 L2A', ?)
            ON CONFLICT(observation_id) DO UPDATE SET
                total_area = excluded.total_area,
                ndvi_mean = excluded.ndvi_mean,
                ndmi_mean = excluded.ndmi_mean,
                valid_pixel_ratio = excluded.valid_pixel_ratio
            """,
            (obs_row["id"], total_area, ndvi_mean, ndmi_mean, valid_ratio, now_iso),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "product_id": scene["product_id"],
        "observation_date": scene["observation_date"],
        "observation_year": obs_year,
        "cloud_percentage": float(scene.get("cloud_percentage") or 0.0),
        "total_area": total_area,
        "ndvi_mean": ndvi_mean,
        "ndmi_mean": ndmi_mean,
        "valid_ratio": valid_ratio,
        "valid_mask": valid_mask,
        "mangrove_mask": mangrove_mask,
        "ndvi": ndvi,
        "ndmi": ndmi,
        "visual_path": rel_vis,
    }
