import numpy as np
from services.mangrove_classifier import classify_mangroves
from utils.raster_utils import build_scl_cloud_mask


def test_cloud_mask_and_mangrove_classification():
    scl = np.array([[4, 8, 6]], dtype=np.uint16)  # 4=veg, 8=cloud, 6=water
    valid = build_scl_cloud_mask(scl)
    assert valid.tolist() == [[True, False, True]]

    ndvi = np.array([[0.62, 0.65, 0.45]], dtype=np.float32)
    ndmi = np.array([[0.25, 0.25, 0.10]], dtype=np.float32)
    worldcover = np.array([[95, 95, 80]], dtype=np.uint8)

    classified = classify_mangroves(ndvi, ndmi, scl, valid, worldcover)
    assert classified.tolist() == [[True, False, False]]
