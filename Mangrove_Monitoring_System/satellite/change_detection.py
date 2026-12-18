import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer
from rasterio.features import shapes
from shapely.geometry import mapping, shape

from .image_processing import align_and_clip_bands, align_two_rasters
from .mangrove_classification import classify_land_and_mangroves, load_mangrove_reference_mask
from .satellite_data import THANE_CREEK_BBOX, CopernicusDataSpaceClient
from .vegetation_analysis import (
    compute_spectral_indices,
    render_index_overlay_png,
    summarize_array_stats,
)

# Change detection class codes (used in change_raster.tif and Leaflet color legend):
# 0 = No Data / Cloud Masked (transparent)
# 1 = Healthy Vegetation / No Significant Change (#14532d Dark Green)
# 2 = Potential Vegetation Loss (#dc2626 Red)
# 3 = Potential Vegetation Gain (#16a34a Green)
# 4 = Requires Investigation (#eab308 Yellow)
# 5 = Water (#2563eb Blue)
CLASS_NODATA = 0
CLASS_HEALTHY_VEG = 1
CLASS_POTENTIAL_LOSS = 2
CLASS_POTENTIAL_GAIN = 3
CLASS_INVESTIGATION = 4
CLASS_WATER = 5

CLASS_RGBA = {
    CLASS_NODATA: (0, 0, 0, 0),
    CLASS_HEALTHY_VEG: (20, 83, 45, 195),     # Dark green
    CLASS_POTENTIAL_LOSS: (220, 38, 38, 225),   # Red
    CLASS_POTENTIAL_GAIN: (22, 163, 74, 215),   # Green
    CLASS_INVESTIGATION: (234, 179, 8, 215),    # Yellow
    CLASS_WATER: (37, 99, 235, 195),            # Blue
}


def compute_pixel_area_ha(transform: Any, crs: Any, height: int, width: int) -> float:
    """Computes accurate single-pixel area in hectares from GeoTIFF CRS & affine transform."""
    px_w = abs(float(transform.a))
    px_h = abs(float(transform.e))
    if crs is not None and getattr(crs, "is_projected", False):
        return (px_w * px_h) / 10000.0

    # Geographic CRS (e.g. EPSG:4326) -> compute center pixel width/height in meters via UTM Zone 43N
    cx = float(transform.c) + (width / 2.0) * float(transform.a)
    cy = float(transform.f) + (height / 2.0) * float(transform.e)
    try:
        tr = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
        x1, y1 = tr.transform(cx, cy)
        x2, _ = tr.transform(cx + px_w, cy)
        _, y2 = tr.transform(cx, cy + px_h)
        area_m2 = abs(x2 - x1) * abs(y2 - y1)
    except Exception:
        lat_rad = math.radians(cy)
        m_per_deg_lon = 111320.0 * math.cos(lat_rad)
        m_per_deg_lat = 110574.0
        area_m2 = (px_w * m_per_deg_lon) * (px_h * m_per_deg_lat)
    return area_m2 / 10000.0


def classify_change_arrays(
    prev_ndvi: np.ndarray,
    curr_ndvi: np.ndarray,
    prev_ndwi: np.ndarray,
    curr_ndwi: np.ndarray,
    prev_nbr: np.ndarray,
    curr_nbr: np.ndarray,
    ref_mask: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Computes multi-index spectral change raster distinguishing water, healthy vegetation,
    potential loss, potential gain, and investigation areas.
    """
    valid = (
        np.isfinite(prev_ndvi)
        & np.isfinite(curr_ndvi)
        & np.isfinite(prev_ndwi)
        & np.isfinite(curr_ndwi)
        & np.isfinite(prev_nbr)
        & np.isfinite(curr_nbr)
    )
    dndvi = np.where(valid, curr_ndvi - prev_ndvi, np.nan).astype(np.float32)
    dndwi = np.where(valid, curr_ndwi - prev_ndwi, np.nan).astype(np.float32)
    dnbr = np.where(valid, curr_nbr - prev_nbr, np.nan).astype(np.float32)

    land_info = classify_land_and_mangroves(curr_ndvi, curr_ndwi, ref_mask)
    water = valid & ((curr_ndwi > 0.15) & (curr_ndvi < 0.15))

    # Vegetated in either period to ignore bare urban rooftops / dry mudflats
    vegetated_any = valid & ((prev_ndvi >= 0.25) | (curr_ndvi >= 0.25)) & (~water)

    loss_mask = vegetated_any & ((dndvi <= -0.15) | ((dndvi <= -0.10) & (dndwi >= 0.08)))
    gain_mask = valid & (~water) & (curr_ndvi >= 0.30) & (dndvi >= 0.12) & (dnbr >= 0.03)
    investigate_mask = vegetated_any & (~loss_mask) & (~gain_mask) & ((dndvi <= -0.06) | (dnbr <= -0.08))
    healthy_mask = valid & (~water) & (~loss_mask) & (~gain_mask) & (~investigate_mask) & (curr_ndvi >= 0.30)

    class_grid = np.zeros(prev_ndvi.shape, dtype=np.uint8)
    class_grid[water] = CLASS_WATER
    class_grid[healthy_mask] = CLASS_HEALTHY_VEG
    class_grid[investigate_mask] = CLASS_INVESTIGATION
    class_grid[gain_mask] = CLASS_POTENTIAL_GAIN
    class_grid[loss_mask] = CLASS_POTENTIAL_LOSS

    return {
        "class_grid": class_grid,
        "valid_mask": valid,
        "dndvi": dndvi,
        "dndwi": dndwi,
        "dnbr": dnbr,
        "land_info": land_info,
    }


def _render_change_overlay_png(class_grid: np.ndarray, out_png: Path) -> Path:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    h, w = class_grid.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    for cls_val, color in CLASS_RGBA.items():
        mask = class_grid == cls_val
        if np.any(mask):
            rgba[mask] = color
    Image.fromarray(rgba, mode="RGBA").save(out_png, format="PNG")
    return out_png


def _extract_class_polygons(
    class_grid: np.ndarray,
    target_class: int,
    label: str,
    transform: Any,
    pixel_area_ha: float,
    dndvi: np.ndarray,
    dndwi: np.ndarray,
    dnbr: np.ndarray,
    ref_mask: Optional[np.ndarray],
    min_pixels: int = 4,
    max_features: int = 60,
) -> Dict[str, Any]:
    mask = (class_grid == target_class).astype(np.uint8)
    features: List[Dict[str, Any]] = []
    if not np.any(mask):
        return {"type": "FeatureCollection", "features": []}

    raw_shapes = []
    for geom_json, val in shapes(mask, mask=(mask == 1), transform=transform):
        if int(val) != 1:
            continue
        geom = shape(geom_json)
        if geom.is_empty:
            continue
        raw_shapes.append(geom)

    # Sort largest polygons first
    raw_shapes.sort(key=lambda g: g.area, reverse=True)
    total_target_px = int(np.sum(mask))
    total_geom_area = sum(g.area for g in raw_shapes) or 1e-12

    for idx, geom in enumerate(raw_shapes[:max_features], start=1):
        est_px = max(1, int(round((geom.area / total_geom_area) * total_target_px)))
        if est_px < min_pixels and len(raw_shapes) > 3:
            continue
        area_ha = round(est_px * pixel_area_ha, 2)
        centroid = geom.centroid
        inside_ref = False
        if ref_mask is not None:
            col = int((centroid.x - transform.c) / transform.a)
            row = int((centroid.y - transform.f) / transform.e)
            if 0 <= row < ref_mask.shape[0] and 0 <= col < ref_mask.shape[1]:
                inside_ref = bool(ref_mask[row, col])

        valid_cls = (class_grid == target_class) & np.isfinite(dndvi)
        mean_dndvi = round(float(np.mean(dndvi[valid_cls])), 4) if np.any(valid_cls) else None
        mean_dndwi = round(float(np.mean(dndwi[valid_cls])), 4) if np.any(valid_cls) else None
        mean_dnbr = round(float(np.mean(dnbr[valid_cls])), 4) if np.any(valid_cls) else None

        features.append(
            {
                "type": "Feature",
                "properties": {
                    "id": idx,
                    "classification": label,
                    "area_ha": area_ha,
                    "inside_mangrove_reference": inside_ref,
                    "ndvi_diff": mean_dndvi,
                    "ndwi_diff": mean_dndwi,
                    "nbr_diff": mean_dnbr,
                    "latitude": round(float(centroid.y), 5),
                    "longitude": round(float(centroid.x), 5),
                    "verification_status": "Requires Human Verification",
                },
                "geometry": mapping(geom),
            }
        )

    return {"type": "FeatureCollection", "features": features}


def run_thane_creek_change_detection(
    previous_year: int,
    current_year: int,
    analysis_period: str,
    boundary_geojson: Dict[str, Any],
    reference_mangrove_geojson: Optional[Dict[str, Any]],
    maps_dir: Path,
    analysis_dir: Path,
    max_cloud_pct: float = 25.0,
    client: Optional[CopernicusDataSpaceClient] = None,
) -> Dict[str, Any]:
    """Executes end-to-end Sentinel-2 Level-2A Change Detection over Thane Creek without GEE."""
    if previous_year >= current_year:
        raise ValueError("Previous year must be earlier than Current year.")

    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"tc_{previous_year}_{current_year}_{analysis_period}_{run_stamp}"
    run_maps_dir = maps_dir / run_id
    run_analysis_dir = analysis_dir / run_id
    run_maps_dir.mkdir(parents=True, exist_ok=True)
    run_analysis_dir.mkdir(parents=True, exist_ok=True)

    cdse = client or CopernicusDataSpaceClient()

    # 1. Acquire real Sentinel-2 Level-2A imagery for both years
    prev_acq = cdse.acquire_period_imagery(
        year=previous_year,
        period_key=analysis_period,
        bbox=THANE_CREEK_BBOX,
        max_cloud_pct=max_cloud_pct,
        output_dir=run_analysis_dir / "raw_prev",
        tag="prev",
    )
    curr_acq = cdse.acquire_period_imagery(
        year=current_year,
        period_key=analysis_period,
        bbox=THANE_CREEK_BBOX,
        max_cloud_pct=max_cloud_pct,
        output_dir=run_analysis_dir / "raw_curr",
        tag="curr",
    )

    # 2. Align bands, resample 20m -> 10m, clip to Thane Creek boundary, and cloud-mask
    prev_clipped = align_and_clip_bands(
        acquired_data=prev_acq,
        boundary_geojson=boundary_geojson,
        out_aligned_tif=run_analysis_dir / f"prev_{previous_year}_aligned.tif",
        out_rgb_png=run_maps_dir / f"prev_{previous_year}_rgb.png",
    )
    curr_clipped = align_and_clip_bands(
        acquired_data=curr_acq,
        boundary_geojson=boundary_geojson,
        out_aligned_tif=run_analysis_dir / f"curr_{current_year}_aligned.tif",
        out_rgb_png=run_maps_dir / f"curr_{current_year}_rgb.png",
    )

    # 3. Guarantee identical spatial grid across both timestamps
    prev_tif, curr_tif = align_two_rasters(
        prev_tif_path=prev_clipped["aligned_tif"],
        curr_tif_path=curr_clipped["aligned_tif"],
        aligned_curr_tif_path=run_analysis_dir / f"curr_{current_year}_matched.tif",
    )

    # 4. Calculate NDVI, NDWI, and NBR from real Sentinel-2 L2A reflectance bands
    prev_idx = compute_spectral_indices(prev_tif)
    curr_idx = compute_spectral_indices(curr_tif)

    transform = curr_idx["transform"]
    crs = curr_idx["crs"]
    bounds = curr_idx["bounds"]
    h, w = curr_idx["ndvi"].shape
    px_ha = compute_pixel_area_ha(transform, crs, h, w)

    # 5. Load Thane Creek mangrove reference dataset (without labeling every green pixel mangrove)
    ref_mask, has_ref = load_mangrove_reference_mask(
        reference_geojson=reference_mangrove_geojson,
        out_shape=(h, w),
        out_transform=transform,
        raster_crs=crs,
    )

    # 6. Classify pixel-wise spectral change
    chg = classify_change_arrays(
        prev_ndvi=prev_idx["ndvi"],
        curr_ndvi=curr_idx["ndvi"],
        prev_ndwi=prev_idx["ndwi"],
        curr_ndwi=curr_idx["ndwi"],
        prev_nbr=prev_idx["nbr"],
        curr_nbr=curr_idx["nbr"],
        ref_mask=ref_mask,
    )
    class_grid = chg["class_grid"]
    valid_mask = chg["valid_mask"]

    # 7. Save GeoTIFF change detection raster + Leaflet overlay PNGs
    change_raster_path = run_analysis_dir / "change_detection_raster.tif"
    with rasterio.open(
        change_raster_path,
        "w",
        driver="GTiff",
        height=h,
        width=w,
        count=1,
        dtype="uint8",
        crs=crs,
        transform=transform,
        nodata=CLASS_NODATA,
    ) as dst:
        dst.write(class_grid, 1)

    change_overlay_png = _render_change_overlay_png(class_grid, run_maps_dir / "change_overlay.png")
    ndvi_png = render_index_overlay_png(curr_idx["ndvi"], "RdYlGn", -0.2, 0.85, run_maps_dir / "ndvi_overlay.png")
    ndwi_png = render_index_overlay_png(curr_idx["ndwi"], "RdBu", -0.6, 0.6, run_maps_dir / "ndwi_overlay.png")
    nbr_png = render_index_overlay_png(curr_idx["nbr"], "PuOr", -0.4, 0.8, run_maps_dir / "nbr_overlay.png")

    # 8. Compute real hectare areas from valid pixel counts
    analysed_px = int(np.sum(valid_mask))
    loss_px = int(np.sum(class_grid == CLASS_POTENTIAL_LOSS))
    gain_px = int(np.sum(class_grid == CLASS_POTENTIAL_GAIN))
    invest_px = int(np.sum(class_grid == CLASS_INVESTIGATION))
    healthy_px = int(np.sum(class_grid == CLASS_HEALTHY_VEG))
    water_px = int(np.sum(class_grid == CLASS_WATER))

    analysed_area_ha = round(analysed_px * px_ha, 2) if analysed_px > 0 else None
    loss_ha = round(loss_px * px_ha, 2) if analysed_px > 0 else None
    gain_ha = round(gain_px * px_ha, 2) if analysed_px > 0 else None
    invest_ha = round(invest_px * px_ha, 2) if analysed_px > 0 else None
    healthy_ha = round(healthy_px * px_ha, 2) if analysed_px > 0 else None
    water_ha = round(water_px * px_ha, 2) if analysed_px > 0 else None

    loss_in_ref_ha = None
    if has_ref and ref_mask is not None and analysed_px > 0:
        loss_in_ref_px = int(np.sum((class_grid == CLASS_POTENTIAL_LOSS) & ref_mask))
        loss_in_ref_ha = round(loss_in_ref_px * px_ha, 2)

    # 9. Extract GeoJSON polygons for Leaflet clickable loss & gain layers
    loss_fc = _extract_class_polygons(
        class_grid, CLASS_POTENTIAL_LOSS, "Potential Vegetation Loss",
        transform, px_ha, chg["dndvi"], chg["dndwi"], chg["dnbr"], ref_mask,
    )
    gain_fc = _extract_class_polygons(
        class_grid, CLASS_POTENTIAL_GAIN, "Potential Vegetation Gain",
        transform, px_ha, chg["dndvi"], chg["dndwi"], chg["dnbr"], ref_mask,
    )
    loss_geojson_path = run_maps_dir / "loss_polygons.geojson"
    gain_geojson_path = run_maps_dir / "gain_polygons.geojson"
    loss_geojson_path.write_text(json.dumps(loss_fc), encoding="utf-8")
    gain_geojson_path.write_text(json.dumps(gain_fc), encoding="utf-8")

    # 10. Compute real index differences
    def _delta(curr_mean: Optional[float], prev_mean: Optional[float]) -> Optional[float]:
        if curr_mean is None or prev_mean is None:
            return None
        return round(curr_mean - prev_mean, 4)

    prev_ndvi_stats = prev_idx["stats"]["ndvi"]
    curr_ndvi_stats = curr_idx["stats"]["ndvi"]
    prev_ndwi_stats = prev_idx["stats"]["ndwi"]
    curr_ndwi_stats = curr_idx["stats"]["ndwi"]
    prev_nbr_stats = prev_idx["stats"]["nbr"]
    curr_nbr_stats = curr_idx["stats"]["nbr"]

    ndvi_diff = _delta(curr_ndvi_stats["mean"], prev_ndvi_stats["mean"])
    ndwi_diff = _delta(curr_ndwi_stats["mean"], prev_ndwi_stats["mean"])
    nbr_diff = _delta(curr_nbr_stats["mean"], prev_nbr_stats["mean"])

    return {
        "runId": run_id,
        "studyAreaId": "thane-creek",
        "previousYear": previous_year,
        "currentYear": current_year,
        "analysisPeriod": analysis_period,
        "periodLabel": curr_acq["period_label"],
        "satelliteSource": "Copernicus Data Space Ecosystem · Sentinel-2 Level-2A",
        "previousAcquisitionDate": prev_acq["scene"].acquisition_date,
        "currentAcquisitionDate": curr_acq["scene"].acquisition_date,
        "previousSceneName": prev_acq["scene"].product_name,
        "currentSceneName": curr_acq["scene"].product_name,
        "previousCloudPct": prev_acq["scene"].cloud_cover_pct,
        "currentCloudPct": curr_acq["scene"].cloud_cover_pct,
        "totalStudyAreaHa": 12450.0,
        "analysedAreaHa": analysed_area_ha,
        "potentialLossHa": loss_ha,
        "potentialGainHa": gain_ha,
        "investigationHa": invest_ha,
        "healthyVegetationHa": healthy_ha,
        "waterHa": water_ha,
        "lossInsideReferenceHa": loss_in_ref_ha,
        "hasReferenceDataset": has_ref,
        "classificationScope": chg["land_info"]["classification_scope"],
        "ndviStats": {
            "previous": prev_ndvi_stats,
            "current": curr_ndvi_stats,
            "difference": ndvi_diff,
        },
        "ndwiStats": {
            "previous": prev_ndwi_stats,
            "current": curr_ndwi_stats,
            "difference": ndwi_diff,
        },
        "nbrStats": {
            "previous": prev_nbr_stats,
            "current": curr_nbr_stats,
            "difference": nbr_diff,
        },
        "bounds": bounds,
        "rasterPaths": {
            "changeRasterTif": str(change_raster_path),
            "prevAlignedTif": str(prev_tif),
            "currAlignedTif": str(curr_tif),
            "prevRgbUrl": f"/static/maps/{run_id}/{prev_clipped['rgb_png'].name}",
            "currRgbUrl": f"/static/maps/{run_id}/{curr_clipped['rgb_png'].name}",
            "changeOverlayUrl": f"/static/maps/{run_id}/{change_overlay_png.name}",
            "ndviOverlayUrl": f"/static/maps/{run_id}/{ndvi_png.name}",
            "ndwiOverlayUrl": f"/static/maps/{run_id}/{ndwi_png.name}",
            "nbrOverlayUrl": f"/static/maps/{run_id}/{nbr_png.name}",
        },
        "geojsonPaths": {
            "lossGeoJsonUrl": f"/static/maps/{run_id}/{loss_geojson_path.name}",
            "gainGeoJsonUrl": f"/static/maps/{run_id}/{gain_geojson_path.name}",
        },
        "lossPolygons": loss_fc,
        "gainPolygons": gain_fc,
        "processingStatus": "Completed" if analysed_px > 0 else "Insufficient Data",
    }
