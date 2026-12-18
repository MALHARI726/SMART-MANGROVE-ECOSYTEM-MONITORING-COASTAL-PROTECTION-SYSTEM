from pathlib import Path
import numpy as np
import rasterio
from rasterio.mask import mask as rio_mask
from shapely.geometry import mapping
import geopandas as gpd


def clip_raster_to_boundary(raster_path: Path, boundary_gdf: gpd.GeoDataFrame, out_path: Path) -> Path:
    with rasterio.open(raster_path) as src:
        gdf_proj = boundary_gdf.to_crs(src.crs)
        geoms = [mapping(geom) for geom in gdf_proj.geometry if geom is not None]
        out_image, out_transform = rio_mask(src, geoms, crop=True)
        out_meta = src.meta.copy()
        out_meta.update({
            "driver": "GTiff",
            "height": out_image.shape[1],
            "width": out_image.shape[2],
            "transform": out_transform,
        })
        with rasterio.open(out_path, "w", **out_meta) as dest:
            dest.write(out_image)
    return out_path


def build_scl_cloud_mask(scl: np.ndarray) -> np.ndarray:
    """Return boolean True for valid cloud-free pixels based on Sentinel-2 SCL band."""
    invalid_classes = {0, 1, 3, 8, 9, 10, 11}
    return ~np.isin(scl, list(invalid_classes))
