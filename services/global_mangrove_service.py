import requests
from config import Config
from services.copernicus_service import record_dataset_metadata


def check_gmw_status() -> dict:
    """Check Global Mangrove Watch (GMW v3.0) availability honestly without fabricating baseline data."""
    local_files = list(Config.MANGROVE_EXTENT_DIR.glob("*.gpkg")) + list(Config.MANGROVE_EXTENT_DIR.glob("*.geojson"))
    if local_files:
        record_dataset_metadata(
            "Global Mangrove Watch (GMW v3.0)",
            "Global Mangrove Watch / Aberystwyth University / JAXA",
            "https://www.globalmangrovewatch.org/",
            "Available",
            acquisition_date="2020-12-31",
            spatial_resolution="25m",
            quality_notes=f"Local baseline vector loaded: {local_files[0].name}",
        )
        return {"status": "Available", "local_file": str(local_files[0])}

    try:
        resp = requests.get(
            "https://zenodo.org/api/records/6894273",
            headers={"User-Agent": "SmartMangroveMonitoring/1.0"},
            timeout=10,
        )
        if resp.ok:
            record_dataset_metadata(
                "Global Mangrove Watch (GMW v3.0)",
                "Global Mangrove Watch / Zenodo",
                "https://www.globalmangrovewatch.org/",
                "Available",
                acquisition_date="2020-12-31",
                spatial_resolution="25m",
                quality_notes="GMW v3.0 Zenodo archive reachable.",
            )
            return {"status": "Available"}
        status_note = f"Automated Zenodo access returned HTTP {resp.status_code}; place GMW shapefile/gpkg in data/mangrove_extent/ for local vector validation."
    except Exception as exc:
        status_note = f"GMW endpoint unreachable: {exc}"

    record_dataset_metadata(
        "Global Mangrove Watch (GMW v3.0)",
        "Global Mangrove Watch",
        "https://www.globalmangrovewatch.org/",
        "Unavailable",
        acquisition_date="2020-12-31",
        spatial_resolution="25m",
        quality_notes=status_note,
    )
    return {"status": "Unavailable", "notes": status_note}
