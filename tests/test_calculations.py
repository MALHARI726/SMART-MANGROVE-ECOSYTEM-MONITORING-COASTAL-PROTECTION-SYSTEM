import numpy as np
from utils.calculations import calculate_ndmi, calculate_ndvi, calculate_percentage_change, pixel_area_km2


def test_ndvi_and_ndmi():
    nir = np.array([[0.5, 0.2]], dtype=np.float32)
    red = np.array([[0.1, 0.2]], dtype=np.float32)
    swir = np.array([[0.25, 0.2]], dtype=np.float32)

    ndvi = calculate_ndvi(nir, red)
    ndmi = calculate_ndmi(nir, swir)

    assert round(float(ndvi[0, 0]), 4) == round((0.5 - 0.1) / (0.5 + 0.1), 4)
    assert float(ndvi[0, 1]) == 0.0
    assert round(float(ndmi[0, 0]), 4) == round((0.5 - 0.25) / (0.5 + 0.25), 4)


def test_percentage_change_and_pixel_area():
    assert calculate_percentage_change(50.0, 2.5, 5.0) == -5.0
    assert calculate_percentage_change(0.0, 1.0, 1.0) == 0.0
    area = pixel_area_km2((72.915, 19.015, 73.045, 19.215), 320, 512)
    assert 0.001 < area < 0.003
