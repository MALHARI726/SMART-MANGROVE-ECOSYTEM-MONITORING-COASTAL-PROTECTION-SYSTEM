from typing import Any, Dict, Optional, Tuple

import geopandas as gpd
import numpy as np
from rasterio.features import rasterize
from shapely.geometry import shape


def load_mangrove_reference_mask(
    reference_geojson: Optional[Dict[str, Any]],
    out_shape: Tuple[int, int],
    out_transform: Any,
    raster_crs: Any,
) -> Tuple[Optional[np.ndarray], bool]:
    """Rasterizes verified Thane Creek mangrove reference polygons onto the raster grid.
    If no reference dataset is available, returns (None, False) so vegetation change
    is reported without falsely claiming confirmed mangrove loss.
    """
    if not reference_geojson or not isinstance(reference_geojson, dict):
        return None, False

    features = reference_geojson.get("features") or []
    geoms = []
    for feat in features:
        geom_obj = feat.get("geometry")
        if not geom_obj:
            continue
        geom = shape(geom_obj)
        if not geom.is_empty:
            geoms.append(geom)

    if not geoms:
        return None, False

    gdf = gpd.GeoDataFrame(geometry=geoms, crs="EPSG:4326")
    if raster_crs and str(raster_crs) != "EPSG:4326":
        gdf = gdf.to_crs(raster_crs)

    burned = rasterize(
        [(g, 1) for g in gdf.geometry],
        out_shape=out_shape,
        transform=out_transform,
        fill=0,
        dtype="uint8",
    )
    return burned == 1, True


def classify_land_and_mangroves(
    ndvi: np.ndarray,
    ndwi: np.ndarray,
    ref_mask: Optional[np.ndarray],
) -> Dict[str, Any]:
    """Separates general vegetation, tidal water, and reference mangrove extent."""
    valid = np.isfinite(ndvi) & np.isfinite(ndwi)
    water_mask = valid & (ndwi > 0.15) & (ndvi < 0.15)
    veg_mask = valid & (~water_mask) & (ndvi >= 0.28)
    healthy_veg_mask = valid & (~water_mask) & (ndvi >= 0.42)

    if ref_mask is not None:
        mangrove_extent_mask = valid & ref_mask & (~water_mask)
        classification_scope = "Reference mangrove polygons applied (Thane Creek baseline extent)"
    else:
        mangrove_extent_mask = None
        classification_scope = (
            "No reference mangrove dataset loaded — reporting general vegetation change "
            "instead of confirmed mangrove loss."
        )

    return {
        "valid_mask": valid,
        "water_mask": water_mask,
        "vegetation_mask": veg_mask,
        "healthy_vegetation_mask": healthy_veg_mask,
        "mangrove_extent_mask": mangrove_extent_mask,
        "has_reference_dataset": ref_mask is not None,
        "classification_scope": classification_scope,
    }
