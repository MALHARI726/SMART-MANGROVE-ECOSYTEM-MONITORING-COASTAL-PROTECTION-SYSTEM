import json
from pathlib import Path
import geopandas as gpd
import requests
from shapely.geometry import shape
from config import Config


def load_thane_creek_boundary() -> gpd.GeoDataFrame:
    """Load official Thane Creek Flamingo Sanctuary GeoJSON or fetch from OpenStreetMap."""
    Config.ensure_directories()
    boundary_file = Config.BOUNDARIES_DIR / "thane_creek_sanctuary.geojson"
    if boundary_file.exists():
        return gpd.read_file(boundary_file)

    url = "https://www.openstreetmap.org/api/0.6/relation/15073373/full.json"
    resp = requests.get(url, headers={"User-Agent": "SmartMangroveMonitoring/1.0"}, timeout=25)
    resp.raise_for_status()
    data = resp.json()

    nodes = {el["id"]: (el["lon"], el["lat"]) for el in data["elements"] if el["type"] == "node"}
    ways = {el["id"]: [nodes[nid] for nid in el["nodes"] if nid in nodes] for el in data["elements"] if el["type"] == "way"}
    rel = next(el for el in data["elements"] if el["type"] == "relation")

    outer_rings = []
    for member in rel.get("members", []):
        if member["type"] == "way" and member.get("role") == "outer" and member["ref"] in ways:
            coords = ways[member["ref"]]
            if len(coords) >= 4:
                if coords[0] != coords[-1]:
                    coords.append(coords[0])
                outer_rings.append({"type": "Polygon", "coordinates": [coords]})

    if not outer_rings:
        raise ValueError("Unable to reconstruct Thane Creek boundary geometry from OSM relation 15073373.")

    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"name": "Thane Creek Flamingo Sanctuary", "osm_id": 15073373},
                "geometry": outer_rings[0] if len(outer_rings) == 1 else {"type": "MultiPolygon", "coordinates": [r["coordinates"] for r in outer_rings]},
            }
        ],
    }
    boundary_file.write_text(json.dumps(geojson), encoding="utf-8")
    return gpd.GeoDataFrame.from_features(geojson["features"], crs="EPSG:4326")


def get_sector_name(lon: float, lat: float) -> str:
    if lat >= 19.165:
        return "Northern Creek — Bhandup / Mulund Coast" if lon < 72.978 else "Northern Creek — Airoli / Kalwa Mangroves"
    if lat >= 19.105:
        return "Central Creek — Kanjurmarg / Vikhroli West" if lon < 72.972 else "Central Creek — Koparkhairane / Ghansoli"
    if lat >= 19.060:
        return "Thane Creek Flamingo Sanctuary Core (Vikhroli–Ghatkopar)" if lon < 72.968 else "Eastern Creek — Vashi / Sanpada Shoreline"
    return "Southern Creek — Trombay / Mankhurd Coast" if lon < 72.968 else "Southern Creek — Nerul / Belapur Estuary"
