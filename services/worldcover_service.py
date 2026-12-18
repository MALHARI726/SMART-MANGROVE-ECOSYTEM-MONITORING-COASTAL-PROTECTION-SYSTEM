from pathlib import Path
import numpy as np
import rasterio
import requests
from config import Config
from services.copernicus_service import record_dataset_metadata


def download_worldcover_raster(width: int = 320, height: int = 512) -> tuple[Path, np.ndarray]:
    """Download real ESA WorldCover 10m (2021 v200) GeoTIFF cropped to Thane Creek."""
    Config.ensure_directories()
    out_path = Config.LANDCOVER_DIR / "esa_worldcover_2021_thane.tif"
    if not out_path.exists():
        bbox_str = ",".join(str(x) for x in Config.THANE_CREEK_BBOX)
        url = (
            f"{Config.PLANETARY_COMPUTER_DATA_URL}/item/crop/{bbox_str}.tif"
            f"?collection=esa-worldcover&item=ESA_WorldCover_10m_2021_v200_N18E072"
            f"&assets=map&width={width}&height={height}"
        )
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        out_path.write_bytes(resp.content)

    with rasterio.open(out_path) as src:
        band = src.read(1)

    record_dataset_metadata(
        "ESA WorldCover 10m Land Cover (2021 v200)",
        "European Space Agency (ESA)",
        "https://esa-worldcover.org/",
        "Available",
        acquisition_date="2021-12-31",
        spatial_resolution="10m",
        quality_notes="Class 95 = Mangroves, Class 50 = Built-up, Class 80 = Permanent Water.",
    )
    return out_path, band
