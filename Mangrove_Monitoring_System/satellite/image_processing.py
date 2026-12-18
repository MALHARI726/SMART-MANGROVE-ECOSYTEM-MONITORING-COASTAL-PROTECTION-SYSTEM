from pathlib import Path
from typing import Any, Dict, Tuple

import geopandas as gpd
import numpy as np
import rasterio
from PIL import Image
from rasterio.mask import mask as rasterio_mask
from rasterio.warp import Resampling, reproject
from shapely.geometry import shape

# Sentinel-2 L2A Scene Classification Layer (SCL) invalid/cloud classes:
# 0 = No Data, 1 = Saturated/Defective, 3 = Cloud Shadows, 8 = Cloud Medium Prob,
# 9 = Cloud High Prob, 10 = Thin Cirrus
CLOUD_AND_INVALID_SCL_CLASSES = (0, 1, 3, 8, 9, 10)


def validate_thane_creek_boundary(boundary_geojson: Dict[str, Any]) -> gpd.GeoDataFrame:
    """Validates Thane Creek GeoJSON boundary using Shapely & GeoPandas."""
    if not isinstance(boundary_geojson, dict):
        raise ValueError("Study area boundary GeoJSON must be a dictionary.")

    geom_dict = (
        boundary_geojson.get("geometry")
        if boundary_geojson.get("type") == "Feature"
        else boundary_geojson
    )
    if not geom_dict:
        raise ValueError("Study area boundary GeoJSON is missing geometry.")

    geom = shape(geom_dict)
    if geom.is_empty or not geom.is_valid:
        geom = geom.buffer(0)
    if geom.is_empty or not geom.is_valid:
        raise ValueError("Invalid Thane Creek geographical boundary geometry.")

    minx, miny, maxx, maxy = geom.bounds
    # Ensure coordinates belong to Thane Creek, Maharashtra, India
    if minx < 72.80 or maxx > 73.15 or miny < 18.95 or maxy > 19.35:
        raise ValueError("Geographical boundary lies outside Thane Creek, Maharashtra.")

    return gpd.GeoDataFrame([{"name": "Thane Creek"}], geometry=[geom], crs="EPSG:4326")


def _resample_band_to_reference(
    src_path: Path,
    ref_profile: Dict[str, Any],
    resampling: Resampling,
    scale_dn_to_reflectance: bool = False,
) -> np.ndarray:
    with rasterio.open(src_path) as src:
        dst_arr = np.full((ref_profile["height"], ref_profile["width"]), np.nan, dtype=np.float32)
        src_data = src.read(1).astype(np.float32)
        if src.nodata is not None:
            src_data[src_data == src.nodata] = np.nan
        if scale_dn_to_reflectance:
            # Sentinel-2 L2A JP2 pixels are typically scaled by 10000
            if np.nanmax(src_data) > 2.0:
                src_data = src_data / 10000.0

        reproject(
            source=src_data,
            destination=dst_arr,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=ref_profile["transform"],
            dst_crs=ref_profile["crs"],
            resampling=resampling,
            src_nodata=np.nan,
            dst_nodata=np.nan,
        )
        return dst_arr


def align_and_clip_bands(
    acquired_data: Dict[str, Any],
    boundary_geojson: Dict[str, Any],
    out_aligned_tif: Path,
    out_rgb_png: Path,
) -> Dict[str, Any]:
    """Aligns Sentinel-2 L2A bands (handling 10m vs 20m resolution), clips to Thane Creek,
    masks clouds/shadows/invalid pixels via SCL, and saves aligned 5-band GeoTIFF + RGB PNG.
    """
    gdf = validate_thane_creek_boundary(boundary_geojson)
    out_aligned_tif.parent.mkdir(parents=True, exist_ok=True)
    out_rgb_png.parent.mkdir(parents=True, exist_ok=True)

    mode = acquired_data.get("mode")
    if mode == "stacked_geotiff":
        stack_path = Path(acquired_data["stack_path"])
        with rasterio.open(stack_path) as src:
            if src.count < 5:
                raise RuntimeError("Sentinel-2 stacked GeoTIFF must contain 5 bands (B03, B04, B08, B12, SCL).")
            gdf_proj = gdf.to_crs(src.crs)
            clipped, out_transform = rasterio_mask(
                src, gdf_proj.geometry, crop=True, nodata=np.nan, filled=True
            )
            profile = src.profile.copy()
            profile.update(
                driver="GTiff",
                height=clipped.shape[1],
                width=clipped.shape[2],
                transform=out_transform,
                count=5,
                dtype="float32",
                nodata=np.nan,
            )
            b03, b04, b08, b12, scl = (
                clipped[0].astype(np.float32),
                clipped[1].astype(np.float32),
                clipped[2].astype(np.float32),
                clipped[3].astype(np.float32),
                clipped[4].astype(np.float32),
            )
    elif mode == "safe_jp2_bands":
        band_paths: Dict[str, Path] = acquired_data["band_paths"]
        with rasterio.open(band_paths["B04"]) as ref_src:
            ref_profile = ref_src.profile.copy()
            b04 = ref_src.read(1).astype(np.float32)
            if ref_src.nodata is not None:
                b04[b04 == ref_src.nodata] = np.nan
            if np.nanmax(b04) > 2.0:
                b04 = b04 / 10000.0

        b03 = _resample_band_to_reference(band_paths["B03"], ref_profile, Resampling.bilinear, True)
        b08 = _resample_band_to_reference(band_paths["B08"], ref_profile, Resampling.bilinear, True)
        b12 = _resample_band_to_reference(band_paths["B12"], ref_profile, Resampling.bilinear, True)
        scl = _resample_band_to_reference(band_paths["SCL"], ref_profile, Resampling.nearest, False)

        tmp_stack = out_aligned_tif.with_suffix(".tmp.tif")
        tmp_profile = ref_profile.copy()
        tmp_profile.update(driver="GTiff", count=5, dtype="float32", nodata=np.nan)
        with rasterio.open(tmp_stack, "w", **tmp_profile) as dst:
            dst.write(np.stack([b03, b04, b08, b12, scl], axis=0))

        with rasterio.open(tmp_stack) as src:
            gdf_proj = gdf.to_crs(src.crs)
            clipped, out_transform = rasterio_mask(
                src, gdf_proj.geometry, crop=True, nodata=np.nan, filled=True
            )
            profile = src.profile.copy()
            profile.update(
                driver="GTiff",
                height=clipped.shape[1],
                width=clipped.shape[2],
                transform=out_transform,
                count=5,
                dtype="float32",
                nodata=np.nan,
            )
            b03, b04, b08, b12, scl = (
                clipped[0].astype(np.float32),
                clipped[1].astype(np.float32),
                clipped[2].astype(np.float32),
                clipped[3].astype(np.float32),
                clipped[4].astype(np.float32),
            )
        tmp_stack.unlink(missing_ok=True)
    else:
        raise ValueError(f"Unsupported acquired imagery mode: {mode}")

    # Apply SCL cloud/shadow mask & validate reflectance bounds
    valid_mask = np.isfinite(b03) & np.isfinite(b04) & np.isfinite(b08) & np.isfinite(b12)
    valid_mask &= (b03 > 0.0) & (b04 > 0.0) & (b08 > 0.0) & (b12 > 0.0)
    scl_rounded = np.where(np.isfinite(scl), np.rint(scl), 0).astype(np.int32)
    cloud_or_invalid = np.isin(scl_rounded, CLOUD_AND_INVALID_SCL_CLASSES)
    in_boundary = np.isfinite(b04)
    valid_mask &= ~cloud_or_invalid

    total_aoi_pixels = int(np.sum(in_boundary))
    cloud_masked_pixels = int(np.sum(in_boundary & cloud_or_invalid))
    cloud_masked_pct = round((cloud_masked_pixels / total_aoi_pixels) * 100.0, 2) if total_aoi_pixels > 0 else 100.0

    for arr in (b03, b04, b08, b12):
        arr[~valid_mask] = np.nan

    with rasterio.open(out_aligned_tif, "w", **profile) as dst:
        dst.write(np.stack([b03, b04, b08, b12, scl], axis=0))
        dst.set_band_description(1, "B03_Green")
        dst.set_band_description(2, "B04_Red")
        dst.set_band_description(3, "B08_NIR")
        dst.set_band_description(4, "B12_SWIR2")
        dst.set_band_description(5, "SCL_Mask")

    # Generate or copy cropped RGB preview for Before/After comparison
    existing_rgb = acquired_data.get("rgb_path")
    if existing_rgb and Path(existing_rgb).exists() and Path(existing_rgb) != out_rgb_png:
        img = Image.open(existing_rgb).convert("RGBA")
        img.save(out_rgb_png, format="PNG")
    elif not out_rgb_png.exists():
        # Build false/natural preview directly from B08/B04/B03 reflectance
        _write_false_color_preview(b08=b08, b04=b04, b03=b03, out_png=out_rgb_png)

    return {
        "aligned_tif": out_aligned_tif,
        "rgb_png": out_rgb_png,
        "valid_pixels": int(np.sum(valid_mask)),
        "total_aoi_pixels": total_aoi_pixels,
        "cloud_masked_pct": cloud_masked_pct,
        "crs": str(profile["crs"]),
        "shape": (int(profile["height"]), int(profile["width"])),
        "transform": profile["transform"],
    }


def _write_false_color_preview(b08: np.ndarray, b04: np.ndarray, b03: np.ndarray, out_png: Path) -> None:
    """Renders a clean PNG preview directly from processed Sentinel-2 bands via Pillow."""
    h, w = b04.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    valid = np.isfinite(b08) & np.isfinite(b04) & np.isfinite(b03)
    r = np.clip(np.nan_to_num(b08, nan=0.0) * 2.5 * 255.0, 0, 255).astype(np.uint8)
    g = np.clip(np.nan_to_num(b04, nan=0.0) * 2.5 * 255.0, 0, 255).astype(np.uint8)
    b = np.clip(np.nan_to_num(b03, nan=0.0) * 2.5 * 255.0, 0, 255).astype(np.uint8)
    rgba[..., 0] = r
    rgba[..., 1] = g
    rgba[..., 2] = b
    rgba[..., 3] = np.where(valid, 255, 0).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(out_png, format="PNG")


def align_two_rasters(
    prev_tif_path: Path, curr_tif_path: Path, aligned_curr_tif_path: Path
) -> Tuple[Path, Path]:
    """Ensures current-year raster matches previous-year CRS, transform, and pixel dimensions."""
    with rasterio.open(prev_tif_path) as ref, rasterio.open(curr_tif_path) as cur:
        same_grid = (
            ref.crs == cur.crs
            and ref.width == cur.width
            and ref.height == cur.height
            and ref.transform == cur.transform
        )
        if same_grid:
            return prev_tif_path, curr_tif_path

        out_profile = ref.profile.copy()
        out_profile.update(driver="GTiff", count=cur.count, dtype="float32", nodata=np.nan)
        aligned_curr_tif_path.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(aligned_curr_tif_path, "w", **out_profile) as dst:
            for band_idx in range(1, cur.count + 1):
                src_band = cur.read(band_idx).astype(np.float32)
                dst_band = np.full((ref.height, ref.width), np.nan, dtype=np.float32)
                resamp = Resampling.nearest if band_idx == 5 else Resampling.bilinear
                reproject(
                    source=src_band,
                    destination=dst_band,
                    src_transform=cur.transform,
                    src_crs=cur.crs,
                    dst_transform=ref.transform,
                    dst_crs=ref.crs,
                    resampling=resamp,
                    src_nodata=np.nan,
                    dst_nodata=np.nan,
                )
                dst.write(dst_band, band_idx)
        return prev_tif_path, aligned_curr_tif_path
