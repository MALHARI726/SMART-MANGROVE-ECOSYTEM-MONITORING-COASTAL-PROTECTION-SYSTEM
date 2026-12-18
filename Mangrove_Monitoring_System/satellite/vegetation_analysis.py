from pathlib import Path
from typing import Any, Dict, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.cm as cm
import numpy as np
import rasterio
from PIL import Image


def safe_normalized_difference(band_a: np.ndarray, band_b: np.ndarray) -> np.ndarray:
    """Computes (A - B) / (A + B) safely handling NaNs, zero denominators, and invalid reflectance."""
    a = band_a.astype(np.float32)
    b = band_b.astype(np.float32)
    denom = a + b
    valid = np.isfinite(a) & np.isfinite(b) & (np.abs(denom) > 1e-6)
    out = np.full(a.shape, np.nan, dtype=np.float32)
    np.divide(a - b, denom, out=out, where=valid)
    return np.clip(out, -1.0, 1.0)


def calculate_ndvi(nir_b08: np.ndarray, red_b04: np.ndarray) -> np.ndarray:
    """NDVI = (NIR - Red) / (NIR + Red) using Sentinel-2 B08 (NIR) and B04 (Red)."""
    return safe_normalized_difference(nir_b08, red_b04)


def calculate_ndwi(green_b03: np.ndarray, nir_b08: np.ndarray) -> np.ndarray:
    """NDWI = (Green - NIR) / (Green + NIR) using Sentinel-2 B03 (Green) and B08 (NIR)."""
    return safe_normalized_difference(green_b03, nir_b08)


def calculate_nbr(nir_b08: np.ndarray, swir2_b12: np.ndarray) -> np.ndarray:
    """NBR = (NIR - SWIR2) / (NIR + SWIR2) using Sentinel-2 B08 (NIR) and B12 (SWIR2)."""
    return safe_normalized_difference(nir_b08, swir2_b12)


def summarize_array_stats(arr: np.ndarray) -> Dict[str, Optional[float]]:
    """Computes real summary statistics; returns None metrics when no valid pixels exist."""
    valid = arr[np.isfinite(arr)]
    total = int(arr.size)
    count = int(valid.size)
    if count == 0:
        return {
            "mean": None,
            "median": None,
            "min": None,
            "max": None,
            "validPixels": 0,
            "totalPixels": total,
        }
    return {
        "mean": round(float(np.mean(valid)), 4),
        "median": round(float(np.median(valid)), 4),
        "min": round(float(np.min(valid)), 4),
        "max": round(float(np.max(valid)), 4),
        "validPixels": count,
        "totalPixels": total,
    }


def compute_spectral_indices(aligned_tif_path: Path) -> Dict[str, Any]:
    """Reads aligned 5-band Sentinel-2 GeoTIFF (B03, B04, B08, B12, SCL) and computes NDVI, NDWI, NBR."""
    with rasterio.open(aligned_tif_path) as src:
        b03 = src.read(1).astype(np.float32)
        b04 = src.read(2).astype(np.float32)
        b08 = src.read(3).astype(np.float32)
        b12 = src.read(4).astype(np.float32)
        transform = src.transform
        crs = src.crs
        bounds = src.bounds

    ndvi = calculate_ndvi(b08, b04)
    ndwi = calculate_ndwi(b03, b08)
    nbr = calculate_nbr(b08, b12)

    return {
        "ndvi": ndvi,
        "ndwi": ndwi,
        "nbr": nbr,
        "stats": {
            "ndvi": summarize_array_stats(ndvi),
            "ndwi": summarize_array_stats(ndwi),
            "nbr": summarize_array_stats(nbr),
        },
        "transform": transform,
        "crs": crs,
        "bounds": [bounds.bottom, bounds.left, bounds.top, bounds.right],
    }


def render_index_overlay_png(
    arr: np.ndarray,
    cmap_name: str,
    vmin: float,
    vmax: float,
    out_png_path: Path,
) -> Path:
    """Exports an index array (NDVI, NDWI, or NBR) as an RGBA PNG overlay with transparent NoData."""
    out_png_path.parent.mkdir(parents=True, exist_ok=True)
    valid = np.isfinite(arr)
    norm = np.clip((np.nan_to_num(arr, nan=0.0) - vmin) / max(1e-6, (vmax - vmin)), 0.0, 1.0)
    colormap = cm.get_cmap(cmap_name)
    rgba = (colormap(norm) * 255.0).astype(np.uint8)
    rgba[..., 3] = np.where(valid, 220, 0).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(out_png_path, format="PNG")
    return out_png_path
