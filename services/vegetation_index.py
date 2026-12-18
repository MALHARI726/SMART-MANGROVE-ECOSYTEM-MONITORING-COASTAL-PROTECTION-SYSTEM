import numpy as np
from utils.calculations import calculate_ndmi, calculate_ndvi


def compute_indices(
    b04: np.ndarray,
    b08: np.ndarray,
    b11: np.ndarray,
    observation_date: str,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute surface-reflectance NDVI and NDMI with PB 04.00 radiometric offset correction."""
    offset = 1000.0 if observation_date >= "2022-01-25" else 0.0
    red = np.maximum(0.0001, (b04.astype(np.float32) - offset) / 10000.0)
    nir = np.maximum(0.0001, (b08.astype(np.float32) - offset) / 10000.0)
    swir = np.maximum(0.0001, (b11.astype(np.float32) - offset) / 10000.0)
    return calculate_ndvi(nir, red), calculate_ndmi(nir, swir)
