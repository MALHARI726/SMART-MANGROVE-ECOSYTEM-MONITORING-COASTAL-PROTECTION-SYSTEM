import json
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List
import requests

from config import Config
from database.db import db_session
from utils.logger import setup_logger

logger = setup_logger()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_and_record_datasets() -> List[Dict[str, Any]]:
    """Probe real external geospatial dataset endpoints and persist metadata in SQLite."""
    now = _now_iso()
    records: List[Dict[str, Any]] = []

    # 1. Copernicus Sentinel-2 L2A (Element84 Earth Search STAC)
    s2_status = "Data Unavailable"
    s2_details = "STAC endpoint unreachable"
    try:
        resp = requests.post(
            Config.SENTINEL_STAC_URL,
            json={
                "collections": ["sentinel-2-l2a"],
                "bbox": list(Config.THANE_CREEK_BBOX),
                "limit": 1,
            },
            timeout=Config.REQUEST_TIMEOUT,
        )
        if resp.ok:
            matched = resp.json().get("numberMatched") or len(resp.json().get("features", []))
            s2_status = "Available"
            s2_details = f"STAC operational; matched scenes in tile 43QBB: {matched}"
        else:
            s2_details = f"HTTP {resp.status_code}"
    except Exception as exc:
        s2_details = str(exc)

    records.append({
        "source_key": "copernicus_sentinel2",
        "name": "Copernicus Sentinel-2 L2A",
        "provider": "European Space Agency / Element84 Earth Search",
        "status": s2_status,
        "endpoint": Config.SENTINEL_STAC_URL,
        "resolution": "10m Multispectral (B02, B03, B04, B08, SCL)",
        "coverage_period": "2020 – 2026",
        "details": s2_details,
        "last_checked_at": now,
    })

    # 2. ESA WorldCover 10m
    wc_status = "Data Unavailable"
    wc_details = "COG endpoint unreachable"
    try:
        resp = requests.head(Config.ESA_WORLDCOVER_2021_COG, timeout=Config.REQUEST_TIMEOUT)
        if resp.ok:
            wc_status = "Available"
            wc_details = "10m v200 tile N18E072 (Class 95 Mangroves, Class 50 Built-up, Class 80 Water)"
        else:
            wc_details = f"HTTP {resp.status_code}"
    except Exception as exc:
        wc_details = str(exc)

    records.append({
        "source_key": "esa_worldcover",
        "name": "ESA WorldCover 10m v200",
        "provider": "European Space Agency (AWS Open Data)",
        "status": wc_status,
        "endpoint": Config.ESA_WORLDCOVER_2021_COG,
        "resolution": "10m Land Cover Classification",
        "coverage_period": "2020 – 2021",
        "details": wc_details,
        "last_checked_at": now,
    })

    # 3. Global Mangrove Watch (Check live v2 API + Zenodo archive)
    gmw_status = "Data Unavailable"
    gmw_details = "Live GMW v2 API unavailable"
    try:
        resp = requests.get(Config.GMW_API_URL, timeout=6)
        if resp.ok:
            gmw_status = "Available"
            gmw_details = "GMW v2 Locations API reachable"
        else:
            gmw_details = f"GMW v2 API HTTP {resp.status_code}"
    except Exception:
        try:
            z_resp = requests.get(Config.GMW_ZENODO_URL, timeout=8)
            if z_resp.ok:
                gmw_status = "Data Unavailable"
                gmw_details = (
                    "Live GMW v2 API unreachable (502); Zenodo v3.0 bulk archive indexed "
                    "(DOI: 10.5281/zenodo.6894273) — real-time pixel processing uses Sentinel-2 & ESA WorldCover"
                )
        except Exception as exc2:
            gmw_details = f"Data Unavailable ({exc2})"

    records.append({
        "source_key": "global_mangrove_watch",
        "name": "Global Mangrove Watch (v3.0)",
        "provider": "Aberystwyth University / UNEP-WCMC",
        "status": gmw_status,
        "endpoint": Config.GMW_API_URL,
        "resolution": "25m Global Mangrove Extent",
        "coverage_period": "1996 – 2020",
        "details": gmw_details,
        "last_checked_at": now,
    })

    # 4. NASA Earthdata (CMR + POWER)
    nasa_status = "Data Unavailable"
    nasa_details = "NASA POWER / CMR unreachable"
    try:
        cmr_resp = requests.get(
            Config.NASA_CMR_URL,
            params={"keyword": "mangrove", "page_size": 1},
            timeout=Config.REQUEST_TIMEOUT,
        )
        end_dt = datetime.now(timezone.utc) - timedelta(days=3)
        start_dt = end_dt - timedelta(days=5)
        pwr_resp = requests.get(
            Config.NASA_POWER_URL,
            params={
                "parameters": "T2M,PRECTOTCORR",
                "community": "RE",
                "longitude": Config.MAP_CENTER[1],
                "latitude": Config.MAP_CENTER[0],
                "start": start_dt.strftime("%Y%m%d"),
                "end": end_dt.strftime("%Y%m%d"),
                "format": "JSON",
            },
            timeout=Config.REQUEST_TIMEOUT,
        )
        if cmr_resp.ok and pwr_resp.ok:
            nasa_status = "Available"
            hits = cmr_resp.headers.get("CMR-Hits", "available")
            nasa_details = f"NASA CMR ({hits} collections) & NASA POWER agroclimatology live"
        else:
            nasa_details = f"CMR {cmr_resp.status_code}, POWER {pwr_resp.status_code}"
    except Exception as exc:
        nasa_details = str(exc)

    records.append({
        "source_key": "nasa_earthdata",
        "name": "NASA Earthdata (CMR & POWER)",
        "provider": "NASA Langley / EOSDIS",
        "status": nasa_status,
        "endpoint": Config.NASA_POWER_URL,
        "resolution": "0.5° Daily Climatology & Granule Catalog",
        "coverage_period": "Real-time / Daily",
        "details": nasa_details,
        "last_checked_at": now,
    })

    # 5. Coastal Marine & Weather Telemetry (Open-Meteo)
    om_status = "Data Unavailable"
    om_details = "Coastal telemetry unreachable"
    try:
        w_resp = requests.get(
            Config.OPEN_METEO_WEATHER_URL,
            params={
                "latitude": Config.MAP_CENTER[0],
                "longitude": Config.MAP_CENTER[1],
                "current": "temperature_2m,rain",
            },
            timeout=Config.REQUEST_TIMEOUT,
        )
        m_resp = requests.get(
            Config.OPEN_METEO_MARINE_URL,
            params={
                "latitude": 19.05,
                "longitude": 72.98,
                "current": "wave_height,sea_level_height_msl",
            },
            timeout=Config.REQUEST_TIMEOUT,
        )
        if w_resp.ok and m_resp.ok:
            om_status = "Available"
            om_details = "Live Thane Creek coastal temperature, rainfall, wave & sea level height"
        else:
            om_details = f"Weather {w_resp.status_code}, Marine {m_resp.status_code}"
    except Exception as exc:
        om_details = str(exc)

    records.append({
        "source_key": "coastal_telemetry",
        "name": "Coastal Marine & Meteorological Telemetry",
        "provider": "Open-Meteo Marine & Atmospheric API",
        "status": om_status,
        "endpoint": Config.OPEN_METEO_MARINE_URL,
        "resolution": "Point Forecast (19.05°N, 72.98°E)",
        "coverage_period": "Live Hourly",
        "details": om_details,
        "last_checked_at": now,
    })

    # 6. In-Situ Water Quality Telemetry (explicitly unavailable without physical buoy feed)
    records.append({
        "source_key": "water_quality_sensors",
        "name": "In-Situ Water Quality Telemetry",
        "provider": "MPCB / Local Estuary Buoy Network",
        "status": "Data Unavailable",
        "endpoint": "N/A",
        "resolution": "In-situ Sensor",
        "coverage_period": "Not Connected",
        "details": "Insufficient Data (Excluded from vulnerability score & reweighted)",
        "last_checked_at": now,
    })

    with db_session() as conn:
        for rec in records:
            conn.execute(
                """
                INSERT INTO dataset_metadata
                    (source_key, name, provider, status, endpoint, resolution, coverage_period, details, last_checked_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_key) DO UPDATE SET
                    name = excluded.name,
                    provider = excluded.provider,
                    status = excluded.status,
                    endpoint = excluded.endpoint,
                    resolution = excluded.resolution,
                    coverage_period = excluded.coverage_period,
                    details = excluded.details,
                    last_checked_at = excluded.last_checked_at
                """,
                (
                    rec["source_key"],
                    rec["name"],
                    rec["provider"],
                    rec["status"],
                    rec["endpoint"],
                    rec["resolution"],
                    rec["coverage_period"],
                    rec["details"],
                    rec["last_checked_at"],
                ),
            )

    return records


def fetch_live_coastal_conditions(force_refresh: bool = False) -> Dict[str, Any]:
    """Fetch real coastal weather, marine sea level, and NASA POWER climatology for Thane Creek."""
    if not force_refresh:
        with db_session() as conn:
            row = conn.execute(
                "SELECT * FROM environmental_conditions ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if row:
                try:
                    created = datetime.strptime(row["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
                        tzinfo=timezone.utc
                    )
                    if (datetime.now(timezone.utc) - created).total_seconds() < 1800:
                        return {
                            "observed_at": row["observed_at"],
                            "temperature_c": row["temperature_c"],
                            "sea_level_m": row["sea_level_m"],
                            "wave_height_m": row["wave_height_m"],
                            "rain_mm": row["rain_mm"],
                            "nasa_power_temp_c": row["nasa_power_temp_c"],
                            "nasa_power_precip_mm": row["nasa_power_precip_mm"],
                            "source_status": json.loads(row["source_status_json"]),
                        }
                except Exception:
                    pass

    temp_c = None
    rain_mm = None
    sea_level_m = None
    wave_height_m = None
    nasa_temp_c = None
    nasa_precip_mm = None
    observed_at = _now_iso()
    source_status: Dict[str, str] = {}

    # Open-Meteo Weather
    try:
        w_resp = requests.get(
            Config.OPEN_METEO_WEATHER_URL,
            params={
                "latitude": Config.MAP_CENTER[0],
                "longitude": Config.MAP_CENTER[1],
                "current": "temperature_2m,rain",
            },
            timeout=Config.REQUEST_TIMEOUT,
        )
        if w_resp.ok:
            cur = w_resp.json().get("current", {})
            temp_c = cur.get("temperature_2m")
            rain_mm = cur.get("rain")
            if cur.get("time"):
                observed_at = cur["time"]
            source_status["weather"] = "Available"
        else:
            source_status["weather"] = "Data Unavailable"
    except Exception as exc:
        logger.warning("Open-Meteo weather fetch failed: %s", exc)
        source_status["weather"] = "Data Unavailable"

    # Open-Meteo Marine
    try:
        m_resp = requests.get(
            Config.OPEN_METEO_MARINE_URL,
            params={
                "latitude": 19.05,
                "longitude": 72.98,
                "current": "wave_height,sea_level_height_msl",
            },
            timeout=Config.REQUEST_TIMEOUT,
        )
        if m_resp.ok:
            cur = m_resp.json().get("current", {})
            sea_level_m = cur.get("sea_level_height_msl")
            wave_height_m = cur.get("wave_height")
            source_status["marine"] = "Available"
        else:
            source_status["marine"] = "Data Unavailable"
    except Exception as exc:
        logger.warning("Open-Meteo marine fetch failed: %s", exc)
        source_status["marine"] = "Data Unavailable"

    # NASA POWER (latest available daily value in past 10 days)
    try:
        end_dt = datetime.now(timezone.utc) - timedelta(days=2)
        start_dt = end_dt - timedelta(days=7)
        p_resp = requests.get(
            Config.NASA_POWER_URL,
            params={
                "parameters": "T2M,PRECTOTCORR",
                "community": "RE",
                "longitude": Config.MAP_CENTER[1],
                "latitude": Config.MAP_CENTER[0],
                "start": start_dt.strftime("%Y%m%d"),
                "end": end_dt.strftime("%Y%m%d"),
                "format": "JSON",
            },
            timeout=Config.REQUEST_TIMEOUT,
        )
        if p_resp.ok:
            params = p_resp.json().get("properties", {}).get("parameter", {})
            t2m_vals = [v for v in params.get("T2M", {}).values() if v is not None and v > -900]
            prec_vals = [v for v in params.get("PRECTOTCORR", {}).values() if v is not None and v > -900]
            if t2m_vals:
                nasa_temp_c = round(float(t2m_vals[-1]), 2)
            if prec_vals:
                nasa_precip_mm = round(float(prec_vals[-1]), 2)
            source_status["nasa_power"] = "Available"
        else:
            source_status["nasa_power"] = "Data Unavailable"
    except Exception as exc:
        logger.warning("NASA POWER fetch failed: %s", exc)
        source_status["nasa_power"] = "Data Unavailable"

    now = _now_iso()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO environmental_conditions
                (observed_at, temperature_c, sea_level_m, wave_height_m, rain_mm,
                 nasa_power_temp_c, nasa_power_precip_mm, source_status_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                observed_at,
                temp_c,
                sea_level_m,
                wave_height_m,
                rain_mm,
                nasa_temp_c,
                nasa_precip_mm,
                json.dumps(source_status),
                now,
            ),
        )

    return {
        "observed_at": observed_at,
        "temperature_c": temp_c,
        "sea_level_m": sea_level_m,
        "wave_height_m": wave_height_m,
        "rain_mm": rain_mm,
        "nasa_power_temp_c": nasa_temp_c,
        "nasa_power_precip_mm": nasa_precip_mm,
        "source_status": source_status,
    }


def get_dataset_metadata() -> List[Dict[str, Any]]:
    """Retrieve stored dataset metadata from SQLite."""
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM dataset_metadata ORDER BY id ASC").fetchall()
    if not rows:
        return check_and_record_datasets()
    return [dict(r) for r in rows]
