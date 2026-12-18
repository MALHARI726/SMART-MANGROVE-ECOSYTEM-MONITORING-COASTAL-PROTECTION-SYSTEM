import math
import numpy as np


def calculate_ndvi(nir: np.ndarray, red: np.ndarray) -> np.ndarray:
    nir_f = nir.astype(np.float32)
    red_f = red.astype(np.float32)
    denom = nir_f + red_f
    ndvi = np.zeros_like(nir_f, dtype=np.float32)
    valid = denom != 0
    ndvi[valid] = (nir_f[valid] - red_f[valid]) / denom[valid]
    return np.clip(ndvi, -1.0, 1.0)


def calculate_ndmi(nir: np.ndarray, swir: np.ndarray) -> np.ndarray:
    nir_f = nir.astype(np.float32)
    swir_f = swir.astype(np.float32)
    denom = nir_f + swir_f
    ndmi = np.zeros_like(nir_f, dtype=np.float32)
    valid = denom != 0
    ndmi[valid] = (nir_f[valid] - swir_f[valid]) / denom[valid]
    return np.clip(ndmi, -1.0, 1.0)


def calculate_percentage_change(earlier_area: float, gain_area: float, loss_area: float) -> float:
    if earlier_area <= 0:
        return 0.0
    net = gain_area - loss_area
    return round((net / earlier_area) * 100.0, 2)


def pixel_area_km2(bbox: tuple[float, float, float, float], width: int, height: int) -> float:
    min_lon, min_lat, max_lon, max_lat = bbox
    mid_lat_rad = math.radians((min_lat + max_lat) / 2.0)
    width_km = (max_lon - min_lon) * (111.32 * math.cos(mid_lat_rad))
    height_km = (max_lat - min_lat) * 110.69
    return (width_km * height_km) / float(width * height)
