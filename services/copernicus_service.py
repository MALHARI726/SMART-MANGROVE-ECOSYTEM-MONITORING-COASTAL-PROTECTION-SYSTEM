from datetime import datetime, timezone
import requests
from config import Config
from database.db import get_connection


def record_dataset_metadata(
    dataset_name: str,
    provider: str,
    source_url: str,
    status: str,
    acquisition_date: str | None = None,
    spatial_resolution: str | None = None,
    quality_notes: str | None = None,
) -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO dataset_metadata (
                dataset_name, provider, acquisition_date, spatial_resolution,
                source_url, processing_date, status, quality_notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(dataset_name) DO UPDATE SET
                provider = excluded.provider,
                acquisition_date = COALESCE(excluded.acquisition_date, dataset_metadata.acquisition_date),
                spatial_resolution = COALESCE(excluded.spatial_resolution, dataset_metadata.spatial_resolution),
                source_url = excluded.source_url,
                processing_date = excluded.processing_date,
                status = excluded.status,
                quality_notes = excluded.quality_notes
            """,
            (
                dataset_name,
                provider,
                acquisition_date,
                spatial_resolution,
                source_url,
                datetime.now(timezone.utc).isoformat(),
                status,
                quality_notes,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_cdse_access_token() -> str | None:
    """Authenticate against Copernicus Data Space Ecosystem if client credentials are provided."""
    if not Config.COPERNICUS_CLIENT_ID or not Config.COPERNICUS_CLIENT_SECRET:
        return None
    resp = requests.post(
        Config.COPERNICUS_TOKEN_URL,
        data={
            "grant_type": "client_credentials",
            "client_id": Config.COPERNICUS_CLIENT_ID,
            "client_secret": Config.COPERNICUS_CLIENT_SECRET,
        },
        timeout=15,
    )
    if resp.ok:
        return resp.json().get("access_token")
    return None


def search_sentinel2_scenes(start_date: str = "2020-01-01", end_date: str = "2026-12-31", max_cloud: float = 18.0) -> list[dict]:
    """Query real Sentinel-2 L2A scenes over Thane Creek via Copernicus STAC and Planetary Computer STAC."""
    bbox = list(Config.THANE_CREEK_BBOX)
    # 1. Check Copernicus Data Space STAC
    try:
        cdse_resp = requests.post(
            Config.COPERNICUS_CATALOGUE_URL,
            json={
                "collections": ["sentinel-2-l2a"],
                "bbox": bbox,
                "datetime": f"{start_date}T00:00:00Z/{end_date}T23:59:59Z",
                "limit": 10,
            },
            timeout=15,
        )
        if cdse_resp.ok and cdse_resp.json().get("features"):
            latest = cdse_resp.json()["features"][0]
            record_dataset_metadata(
                "Copernicus Sentinel-2 L2A (CDSE Catalogue)",
                "European Space Agency / Copernicus Data Space Ecosystem",
                "https://dataspace.copernicus.eu/",
                "Available",
                acquisition_date=str(latest["properties"].get("datetime", ""))[:10],
                spatial_resolution="10m (B04, B08) / 20m (B11, SCL)",
                quality_notes=f"CDSE STAC live. Latest scene: {latest['id']}",
            )
    except Exception as exc:
        record_dataset_metadata(
            "Copernicus Sentinel-2 L2A (CDSE Catalogue)",
            "European Space Agency / Copernicus Data Space Ecosystem",
            "https://dataspace.copernicus.eu/",
            "Unavailable",
            quality_notes=f"CDSE STAC error: {exc}",
        )

    # 2. Query Planetary Computer STAC per year for clean cloud-filtered COG scenes
    scenes: list[dict] = []
    start_year = int(start_date[:4])
    end_year = int(end_date[:4])
    for yr in range(start_year, end_year + 1):
        try:
            r = requests.post(
                Config.PLANETARY_COMPUTER_STAC_URL,
                json={
                    "collections": ["sentinel-2-l2a"],
                    "bbox": bbox,
                    "datetime": f"{yr}-01-01T00:00:00Z/{yr}-12-31T23:59:59Z",
                    "query": {"eo:cloud_cover": {"lt": max_cloud}},
                    "sortby": [{"field": "properties.eo:cloud_cover", "direction": "asc"}],
                    "limit": 5,
                },
                timeout=15,
            )
            if r.ok:
                for feat in r.json().get("features", []):
                    if "T43QBB" not in feat["id"]:
                        continue
                    dt = str(feat["properties"].get("datetime", ""))[:10]
                    scenes.append(
                        {
                            "product_id": feat["id"],
                            "observation_date": dt,
                            "year": int(dt[:4]),
                            "cloud_percentage": float(feat["properties"].get("eo:cloud_cover", 0.0)),
                            "platform": feat["properties"].get("platform", "Sentinel-2"),
                        }
                    )
        except Exception:
            continue

    scenes.sort(key=lambda s: s["observation_date"])
    record_dataset_metadata(
        "Sentinel-2 L2A Multispectral Reflectance (Planetary Computer STAC)",
        "ESA Copernicus / Microsoft Planetary Computer",
        "https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a",
        "Available" if scenes else "Unavailable",
        acquisition_date=scenes[-1]["observation_date"] if scenes else None,
        spatial_resolution="10m / 20m",
        quality_notes=f"{len(scenes)} cloud-filtered scenes indexed for tile T43QBB.",
    )
    return scenes
