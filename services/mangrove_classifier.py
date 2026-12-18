import numpy as np


def classify_mangroves(
    ndvi: np.ndarray,
    ndmi: np.ndarray,
    scl: np.ndarray,
    valid_mask: np.ndarray,
    worldcover: np.ndarray,
) -> np.ndarray:
    """
    Classify mangrove vegetation by combining Sentinel-2 spectral indices (NDVI & NDMI),
    SCL open-water exclusion, and ESA WorldCover 10m baseline suitability.
    """
    baseline_habitat = np.isin(worldcover, [95, 90, 10, 80])
    not_open_water = scl != 6
    spectral_mangrove = (ndvi >= 0.24) & (ndmi >= -0.05) & not_open_water
    dense_core = (worldcover == 95) & (ndvi >= 0.19) & not_open_water
    return valid_mask & ((baseline_habitat & spectral_mangrove) | dense_core)
