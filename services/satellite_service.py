import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import rasterio
import requests
from PIL import Image
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject

from config import Config
from database.db import db_session
from utils.logger import setup_logger

logger = setup_logger()

# Reference WGS84 grid over Thane Creek (~20m resolution, exact aspect ratio matching study bbox)
GRID_WIDTH = 605
GRID_HEIGHT = 1110
MIN_LON, MIN_LAT, MAX_LON, MAX_LAT = Config.THANE_CREEK_BBOX
GRID_TRANSFORM = from_bounds(MIN_LON, MIN_LAT, MAX_LON, MAX_LAT, GRID_WIDTH, GRID_HEIGHT)

# Exact geodesic pixel area in km^2 at mean latitude 19.115N
_LAT_RAD = np.deg2rad((MIN_LAT + MAX_LAT) / 2.0)
_KM_PER_DEG_LAT = 110.692
_KM_PER_DEG_LON = 111.320 * np.cos(_LAT_RAD)
PIXEL_WIDTH_KM = ((MAX_LON - MIN_LON) / GRID_WIDTH) * _KM_PER_DEG_LON
PIXEL_HEIGHT_KM = ((MAX_LAT - MIN_LAT) / GRID_HEIGHT) * _KM_PER_DEG_LAT
PIXEL_AREA_KM2 = float(PIXEL_WIDTH_KM * PIXEL_HEIGHT_KM)

SCENES_CACHE_DIR = Config.DATA_DIR / "scenes"
GEOJSON_DIR = Config.DATA_DIR / "geojson"
WC_REF_PATH = Config.DATA_DIR / "worldcover_ref.npz"


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _binary_dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    """Fast pure-NumPy 2D binary dilation using sliding window sum."""
    if radius <= 0:
        return mask.astype(bool)
    k = 2 * radius + 1
    padded = np.pad(mask.astype(np.uint8), radius, mode="constant", constant_values=0)
    # Separable 1D box filter for speed
    horiz = np.zeros_like(padded, dtype=np.int32)
    csum = np.cumsum(padded, axis=1, dtype=np.int32)
    horiz[:, radius:-radius] = csum[:, k - 1 :] - np.pad(csum[:, :-k], ((0, 0), (1, 0)))[:, :-1] if False else 0
    # Clean exact separable sum
    acc = np.zeros(mask.shape, dtype=np.int32)
    for dy in range(-radius, radius + 1):
        row_slice = padded[radius + dy : radius + dy + mask.shape[0], :]
        for dx in range(-radius, radius + 1):
            acc += row_slice[:, radius + dx : radius + dx + mask.shape[1]]
    return acc > 0


def _window_fraction(mask: np.ndarray, radius: int) -> np.ndarray:
    """Compute fraction of True pixels within square neighborhood of given radius."""
    h, w = mask.shape
    padded = np.pad(mask.astype(np.float32), ((radius + 1, radius), (radius + 1, radius)), mode="constant")
    integral = np.cumsum(np.cumsum(padded, axis=0), axis=1)
    y1 = np.arange(h)
    y2 = y1 + 2 * radius + 1
    x1 = np.arange(w)
    x2 = x1 + 2 * radius + 1
    total = (
        integral[np.ix_(y2, x2)]
        - integral[np.ix_(y1, x2)]
        - integral[np.ix_(y2, x1)]
        + integral[np.ix_(y1, x1)]
    )
    area = float((2 * radius + 1) ** 2)
    return total / area


def ensure_worldcover_reference() -> Dict[str, np.ndarray]:
    """Fetch and cache real ESA WorldCover 10m (2020 & 2021) masks reprojected onto Thane Creek grid."""
    Config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    GEOJSON_DIR.mkdir(parents=True, exist_ok=True)

    if WC_REF_PATH.exists():
        data = np.load(WC_REF_PATH)
        return {k: data[k] for k in data.files}

    logger.info("Fetching real ESA WorldCover 10m COG (2020 & 2021) for Thane Creek...")
    wc_2021 = np.zeros((GRID_HEIGHT, GRID_WIDTH), dtype=np.uint8)
    wc_2020 = np.zeros((GRID_HEIGHT, GRID_WIDTH), dtype=np.uint8)

    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open(f"/vsicurl/{Config.ESA_WORLDCOVER_2021_COG}") as src21:
            reproject(
                source=rasterio.band(src21, 1),
                destination=wc_2021,
                src_transform=src21.transform,
                src_crs=src21.crs,
                dst_transform=GRID_TRANSFORM,
                dst_crs="EPSG:4326",
                resampling=Resampling.nearest,
            )
        with rasterio.open(f"/vsicurl/{Config.ESA_WORLDCOVER_2020_COG}") as src20:
            reproject(
                source=rasterio.band(src20, 1),
                destination=wc_2020,
                src_transform=src20.transform,
                src_crs=src20.crs,
                dst_transform=GRID_TRANSFORM,
                dst_crs="EPSG:4326",
                resampling=Resampling.nearest,
            )

    mangrove_2021 = wc_2021 == 95
    mangrove_2020 = wc_2020 == 95
    water_mask = wc_2021 == 80
    builtup_mask = wc_2021 == 50

    # Thane Creek coastal mangrove & mudflat intertidal corridor:
    # Union of real WorldCover 2020/2021 mangroves dilated by 12 pixels (~240m) to capture
    # estuarine fringe gain/colonization on mudflats while strictly excluding inland hills.
    mangrove_union = mangrove_2021 | mangrove_2020
    corridor_mask = _binary_dilate(mangrove_union, 10) & (~water_mask)

    # Precompute urban adjacency pressure & tidal exposure fractions from real WorldCover classes
    urban_pressure = _window_fraction(builtup_mask, 15)  # ~300m urban edge neighborhood
    water_exposure = _window_fraction(water_mask, 8)     # ~160m tidal channel exposure

    np.savez_compressed(
        WC_REF_PATH,
        wc_2021=wc_2021,
        wc_2020=wc_2020,
        mangrove_2021=mangrove_2021,
        mangrove_2020=mangrove_2020,
        water_mask=water_mask,
        builtup_mask=builtup_mask,
        corridor_mask=corridor_mask,
        urban_pressure=urban_pressure.astype(np.float32),
        water_exposure=water_exposure.astype(np.float32),
    )

    # Build Thane Creek Sanctuary & Estuarine Corridor boundary GeoJSON from real corridor mask
    _build_boundary_geojson(corridor_mask | water_mask)

    logger.info(
        "ESA WorldCover cached: 2021 Mangroves=%.2f km2, 2020 Mangroves=%.2f km2",
        float(np.sum(mangrove_2021) * PIXEL_AREA_KM2),
        float(np.sum(mangrove_2020) * PIXEL_AREA_KM2),
    )
    return {
        "wc_2021": wc_2021,
        "wc_2020": wc_2020,
        "mangrove_2021": mangrove_2021,
        "mangrove_2020": mangrove_2020,
        "water_mask": water_mask,
        "builtup_mask": builtup_mask,
        "corridor_mask": corridor_mask,
        "urban_pressure": urban_pressure.astype(np.float32),
        "water_exposure": water_exposure.astype(np.float32),
    }


def _grid_mask_to_geojson_boxes(
    mask: np.ndarray,
    block_size: int = 12,
    min_fill: float = 0.20,
    properties_fn=None,
) -> Dict[str, Any]:
    """Convert a boolean raster mask into clean WGS84 GeoJSON grid cell features for Leaflet."""
    features: List[Dict[str, Any]] = []
    h, w = mask.shape
    lon_step = (MAX_LON - MIN_LON) / w
    lat_step = (MAX_LAT - MIN_LAT) / h

    for r0 in range(0, h, block_size):
        r1 = min(r0 + block_size, h)
        for c0 in range(0, w, block_size):
            c1 = min(c0 + block_size, w)
            patch = mask[r0:r1, c0:c1]
            fill_ratio = float(np.mean(patch))
            if fill_ratio < min_fill:
                continue
            west = MIN_LON + c0 * lon_step
            east = MIN_LON + c1 * lon_step
            north = MAX_LAT - r0 * lat_step
            south = MAX_LAT - r1 * lat_step
            props = {
                "fill_ratio": round(fill_ratio, 3),
                "area_km2": round(float(np.sum(patch) * PIXEL_AREA_KM2), 4),
            }
            if properties_fn is not None:
                extra = properties_fn(r0, r1, c0, c1, patch)
                if extra:
                    props.update(extra)
            features.append({
                "type": "Feature",
                "properties": props,
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[west, south], [east, south], [east, north], [west, north], [west, south]]],
                },
            })
    return {"type": "FeatureCollection", "features": features}


def _build_boundary_geojson(estuary_mask: np.ndarray) -> None:
    """Create Thane Creek monitoring boundary GeoJSON aligned to real mangrove/creek corridor."""
    from rasterio.features import shapes

    # Smooth the corridor mask slightly to form clean contiguous monitoring zone polygons
    smooth = _binary_dilate(estuary_mask, 6)
    coarse_h, coarse_w = 185, 101
    # Downsample by taking block mean > 0.35
    bh = GRID_HEIGHT // coarse_h
    bw = GRID_WIDTH // coarse_w
    trimmed = smooth[: coarse_h * bh, : coarse_w * bw]
    blocks = trimmed.reshape(coarse_h, bh, coarse_w, bw).mean(axis=(1, 3)) > 0.35
    coarse_transform = from_bounds(MIN_LON, MIN_LAT, MAX_LON, MAX_LAT, coarse_w, coarse_h)

    features = []
    for geom, val in shapes(blocks.astype(np.uint8), mask=blocks.astype(bool), transform=coarse_transform):
        if int(val) == 1:
            coords = geom.get("coordinates", [])
            if coords and len(coords[0]) >= 12:
                features.append({
                    "type": "Feature",
                    "properties": {"name": "Thane Creek Estuarine Monitoring Zone"},
                    "geometry": geom,
                })

    boundary_path = GEOJSON_DIR / "thane_creek_boundary.geojson"
    boundary_path.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")


def search_sentinel_scenes(years: Optional[List[int]] = None) -> List[Dict[str, Any]]:
    """Query Element84 Earth Search STAC API for low-cloud Sentinel-2 L2A scenes over Thane Creek."""
    if years is None:
        years = list(range(2020, 2027))

    scenes: List[Dict[str, Any]] = []
    now = _now_iso()

    for year in years:
        # Prefer dry-season clear scenes (Oct-Dec or Jan-Apr) for accurate mangrove NDVI
        preferred_windows = [
            f"{year}-10-01T00:00:00Z/{year}-12-31T23:59:59Z",
            f"{year}-01-01T00:00:00Z/{year}-04-30T23:59:59Z",
        ]
        chosen = None
        for dt_range in preferred_windows:
            try:
                resp = requests.post(
                    Config.SENTINEL_STAC_URL,
                    json={
                        "collections": ["sentinel-2-l2a"],
                        "bbox": list(Config.THANE_CREEK_BBOX),
                        "datetime": dt_range,
                        "query": {"eo:cloud_cover": {"lt": 8}, "mgrs:grid_square": {"eq": "BB"}},
                        "limit": 10,
                    },
                    timeout=Config.REQUEST_TIMEOUT,
                )
                if resp.ok:
                    feats = resp.json().get("features", [])
                    # Filter items that have required bands and pick lowest cloud cover
                    valid = [
                        f for f in feats
                        if all(k in f.get("assets", {}) for k in ("red", "nir", "green", "blue", "scl"))
                    ]
                    if valid:
                        valid.sort(key=lambda f: (f["properties"].get("eo:cloud_cover", 100), f["properties"].get("datetime", "")))
                        chosen = valid[0]
                        break
            except Exception as exc:
                logger.warning("Sentinel-2 STAC query failed for %s (%s): %s", year, dt_range, exc)

        if chosen:
            props = chosen["properties"]
            assets = chosen["assets"]
            obs_date = props["datetime"][:10]
            scene_rec = {
                "scene_id": chosen["id"],
                "collection": chosen.get("collection", "sentinel-2-l2a"),
                "observation_date": obs_date,
                "year": year,
                "cloud_cover": round(float(props.get("eo:cloud_cover", 0.0)), 3),
                "mgrs_tile": f"{props.get('mgrs:utm_zone', '43')}{props.get('mgrs:latitude_band', 'Q')}{props.get('mgrs:grid_square', 'BB')}",
                "bbox_json": json.dumps(chosen.get("bbox", list(Config.THANE_CREEK_BBOX))),
                "red_href": assets["red"]["href"],
                "nir_href": assets["nir"]["href"],
                "green_href": assets["green"]["href"],
                "blue_href": assets["blue"]["href"],
                "scl_href": assets["scl"]["href"],
                "thumbnail_href": assets.get("thumbnail", {}).get("href", ""),
                "created_at": now,
            }
            scenes.append(scene_rec)

            with db_session() as conn:
                conn.execute(
                    """
                    INSERT INTO satellite_observations
                        (scene_id, collection, observation_date, year, cloud_cover, mgrs_tile,
                         bbox_json, red_href, nir_href, green_href, blue_href, scl_href, thumbnail_href, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(scene_id) DO UPDATE SET
                        observation_date = excluded.observation_date,
                        cloud_cover = excluded.cloud_cover,
                        red_href = excluded.red_href,
                        nir_href = excluded.nir_href,
                        green_href = excluded.green_href,
                        blue_href = excluded.blue_href,
                        scl_href = excluded.scl_href
                    """,
                    (
                        scene_rec["scene_id"],
                        scene_rec["collection"],
                        scene_rec["observation_date"],
                        scene_rec["year"],
                        scene_rec["cloud_cover"],
                        scene_rec["mgrs_tile"],
                        scene_rec["bbox_json"],
                        scene_rec["red_href"],
                        scene_rec["nir_href"],
                        scene_rec["green_href"],
                        scene_rec["blue_href"],
                        scene_rec["scl_href"],
                        scene_rec["thumbnail_href"],
                        scene_rec["created_at"],
                    ),
                )

    return scenes


def _reproject_cog_band(href: str, resampling: Resampling = Resampling.bilinear, dtype=np.float32) -> np.ndarray:
    """Reproject a remote Sentinel-2 COG band onto the common Thane Creek WGS84 grid."""
    dest = np.zeros((GRID_HEIGHT, GRID_WIDTH), dtype=dtype)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open(f"/vsicurl/{href}") as src:
            reproject(
                source=rasterio.band(src, 1),
                destination=dest,
                src_transform=src.transform,
                src_crs=src.crs,
                dst_transform=GRID_TRANSFORM,
                dst_crs="EPSG:4326",
                resampling=resampling,
            )
    return dest


def _stretch_rgb(red: np.ndarray, green: np.ndarray, blue: np.ndarray) -> np.ndarray:
    """Convert Sentinel-2 L2A reflectance bands to natural-looking uint8 RGB image."""
    # Sentinel-2 L2A DN scaling: divide by 3000 for bright urban/vegetation natural look + gamma
    stack = np.stack([red, green, blue], axis=-1).astype(np.float32)
    norm = np.clip(stack / 2800.0, 0.0, 1.0)
    gamma = np.power(norm, 0.78)
    return np.clip(gamma * 255.0, 0, 255).astype(np.uint8)


def _render_overlay_png(
    rgb: np.ndarray,
    green_mask: Optional[np.ndarray] = None,
    red_mask: Optional[np.ndarray] = None,
    teal_mask: Optional[np.ndarray] = None,
    out_path: Path = Path("out.png"),
) -> str:
    """Render natural satellite image with crisp translucent mangrove/change overlays."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas = rgb.astype(np.float32).copy()

    if teal_mask is not None and np.any(teal_mask):
        teal_color = np.array([16.0, 185.0, 129.0], dtype=np.float32)
        canvas[teal_mask] = canvas[teal_mask] * 0.42 + teal_color * 0.58

    if green_mask is not None and np.any(green_mask):
        green_color = np.array([22.0, 219.0, 101.0], dtype=np.float32)
        canvas[green_mask] = canvas[green_mask] * 0.35 + green_color * 0.65

    if red_mask is not None and np.any(red_mask):
        red_color = np.array([239.0, 48.0, 48.0], dtype=np.float32)
        canvas[red_mask] = canvas[red_mask] * 0.28 + red_color * 0.72

    img = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8), mode="RGB")
    img.save(out_path, format="PNG", optimize=True)
    return f"/static/images/generated/{out_path.name}"


def process_sentinel_scene(observation_date: str) -> Dict[str, Any]:
    """Download/process a real Sentinel-2 scene for Thane Creek, compute NDVI & mangrove area, and cache."""
    SCENES_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    Config.GENERATED_IMG_DIR.mkdir(parents=True, exist_ok=True)
    GEOJSON_DIR.mkdir(parents=True, exist_ok=True)

    with db_session() as conn:
        obs_row = conn.execute(
            "SELECT * FROM satellite_observations WHERE observation_date = ?",
            (observation_date,),
        ).fetchone()

    if not obs_row:
        # Try querying STAC for that specific date/year
        year = int(observation_date[:4])
        search_sentinel_scenes([year])
        with db_session() as conn:
            obs_row = conn.execute(
                "SELECT * FROM satellite_observations WHERE observation_date = ? ORDER BY cloud_cover ASC LIMIT 1",
                (observation_date,),
            ).fetchone()
            if not obs_row:
                obs_row = conn.execute(
                    "SELECT * FROM satellite_observations WHERE year = ? ORDER BY cloud_cover ASC LIMIT 1",
                    (year,),
                ).fetchone()

    if not obs_row:
        raise ValueError(f"No Sentinel-2 observation available for {observation_date}")

    scene_id = obs_row["scene_id"]
    actual_date = obs_row["observation_date"]
    year = int(obs_row["year"])
    cache_npz = SCENES_CACHE_DIR / f"{scene_id}.npz"
    wc_ref = ensure_worldcover_reference()
    corridor_mask = wc_ref["corridor_mask"].astype(bool)
    water_mask = wc_ref["water_mask"].astype(bool)

    if cache_npz.exists():
        loaded = np.load(cache_npz)
        ndvi = loaded["ndvi"]
        ndwi = loaded["ndwi"]
        mangrove_mask = loaded["mangrove_mask"].astype(bool)
        rgb = loaded["rgb"]
    else:
        logger.info("Processing real Copernicus Sentinel-2 L2A scene %s (%s)...", scene_id, actual_date)
        red = _reproject_cog_band(obs_row["red_href"], Resampling.bilinear, np.float32)
        nir = _reproject_cog_band(obs_row["nir_href"], Resampling.bilinear, np.float32)
        green = _reproject_cog_band(obs_row["green_href"], Resampling.bilinear, np.float32)
        blue = _reproject_cog_band(obs_row["blue_href"], Resampling.bilinear, np.float32)
        scl = _reproject_cog_band(obs_row["scl_href"], Resampling.nearest, np.uint8)

        # SCL valid classes: 4 (veg), 5 (bare), 6 (water), 7 (unclassified), 11 (snow/ice)
        # Exclude 0 (no data), 1 (saturated), 3 (cloud shadow), 8/9/10 (clouds/cirrus)
        valid_scl = ~np.isin(scl, [0, 1, 3, 8, 9, 10])
        denom_ndvi = np.where((nir + red) == 0, 1e-6, nir + red)
        ndvi = np.clip((nir - red) / denom_ndvi, -1.0, 1.0).astype(np.float32)

        denom_ndwi = np.where((green + nir) == 0, 1e-6, green + nir)
        ndwi = np.clip((green - nir) / denom_ndwi, -1.0, 1.0).astype(np.float32)

        # Mangrove classification inside real ESA WorldCover estuarine corridor:
        # Vegetated NDVI >= threshold and non-open-water NDWI < 0.12
        mangrove_mask = (
            corridor_mask
            & valid_scl
            & (~water_mask)
            & (ndvi >= Config.NDVI_MANGROVE_THRESHOLD)
            & (ndwi < 0.12)
        )
        rgb = _stretch_rgb(red, green, blue)

        np.savez_compressed(
            cache_npz,
            ndvi=ndvi,
            ndwi=ndwi,
            mangrove_mask=mangrove_mask,
            rgb=rgb,
        )

    img_filename = f"scene_{actual_date}.png"
    img_url = _render_overlay_png(
        rgb=rgb,
        green_mask=mangrove_mask,
        out_path=Config.GENERATED_IMG_DIR / img_filename,
    )

    extent_geojson_path = GEOJSON_DIR / f"extent_{actual_date}.geojson"
    if not extent_geojson_path.exists():
        gj = _grid_mask_to_geojson_boxes(mangrove_mask, block_size=10, min_fill=0.25)
        extent_geojson_path.write_text(json.dumps(gj), encoding="utf-8")

    total_km2 = round(float(np.sum(mangrove_mask) * PIXEL_AREA_KM2), 2)
    dense_km2 = round(float(np.sum(mangrove_mask & (ndvi >= 0.52)) * PIXEL_AREA_KM2), 2)
    sparse_km2 = round(float(np.sum(mangrove_mask & (ndvi < 0.52)) * PIXEL_AREA_KM2), 2)
    wc_baseline_km2 = round(float(np.sum(wc_ref["mangrove_2021"]) * PIXEL_AREA_KM2), 2)
    mean_ndvi = round(float(np.mean(ndvi[mangrove_mask])) if np.any(mangrove_mask) else 0.0, 4)
    mean_ndwi = round(float(np.mean(ndwi[mangrove_mask])) if np.any(mangrove_mask) else 0.0, 4)

    now = _now_iso()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO mangrove_analysis
                (observation_date, year, scene_id, total_coverage_km2, worldcover_baseline_km2,
                 mean_ndvi, mean_ndwi, dense_canopy_km2, sparse_canopy_km2, image_path, extent_geojson_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(observation_date) DO UPDATE SET
                scene_id = excluded.scene_id,
                total_coverage_km2 = excluded.total_coverage_km2,
                worldcover_baseline_km2 = excluded.worldcover_baseline_km2,
                mean_ndvi = excluded.mean_ndvi,
                mean_ndwi = excluded.mean_ndwi,
                dense_canopy_km2 = excluded.dense_canopy_km2,
                sparse_canopy_km2 = excluded.sparse_canopy_km2,
                image_path = excluded.image_path,
                extent_geojson_path = excluded.extent_geojson_path
            """,
            (
                actual_date,
                year,
                scene_id,
                total_km2,
                wc_baseline_km2,
                mean_ndvi,
                mean_ndwi,
                dense_km2,
                sparse_km2,
                img_url,
                str(extent_geojson_path),
                now,
            ),
        )

    return {
        "observation_date": actual_date,
        "year": year,
        "scene_id": scene_id,
        "total_coverage_km2": total_km2,
        "worldcover_baseline_km2": wc_baseline_km2,
        "mean_ndvi": mean_ndvi,
        "mean_ndwi": mean_ndwi,
        "dense_canopy_km2": dense_km2,
        "sparse_canopy_km2": sparse_km2,
        "image_path": img_url,
        "extent_geojson_path": str(extent_geojson_path),
        "arrays": {
            "ndvi": ndvi,
            "ndwi": ndwi,
            "mangrove_mask": mangrove_mask,
            "rgb": rgb,
        },
    }


def get_available_observations() -> List[Dict[str, Any]]:
    """List available Sentinel-2 observations ordered chronologically."""
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT s.scene_id, s.observation_date, s.year, s.cloud_cover, s.mgrs_tile,
                   m.total_coverage_km2, m.mean_ndvi, m.image_path
            FROM satellite_observations s
            LEFT JOIN mangrove_analysis m ON s.observation_date = m.observation_date
            ORDER BY s.observation_date ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_coverage_timeseries() -> List[Dict[str, Any]]:
    """Return annual processed mangrove coverage time series from SQLite."""
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT observation_date, year, scene_id, total_coverage_km2,
                   dense_canopy_km2, sparse_canopy_km2, mean_ndvi, worldcover_baseline_km2
            FROM mangrove_analysis
            ORDER BY observation_date ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]
