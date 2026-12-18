from datetime import datetime, timezone
import requests
from services.copernicus_service import record_dataset_metadata


def fetch_environmental_data() -> dict:
    """Fetch real meteorological and marine observations for Thane Creek from Open-Meteo."""
    lat, lon = 19.115, 72.978
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    result = {
        "recorded_date": today,
        "temperature_c": None,
        "precipitation_mm": None,
        "precipitation_30d_mm": None,
        "wind_speed_kmh": None,
        "wave_height_m": None,
        "sea_level_msl_m": None,
        "water_quality_status": "Unavailable — No public real-time CPCB/MPCB Thane Creek sensor feed",
    }

    try:
        w = requests.get(
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,precipitation,wind_speed_10m&daily=precipitation_sum&past_days=30&forecast_days=1",
            timeout=10,
        )
        if w.ok:
            wj = w.json()
            cur = wj.get("current", {})
            result["temperature_c"] = cur.get("temperature_2m")
            result["precipitation_mm"] = cur.get("precipitation")
            result["wind_speed_kmh"] = cur.get("wind_speed_10m")
            daily_rain = wj.get("daily", {}).get("precipitation_sum", [])
            result["precipitation_30d_mm"] = round(sum(x for x in daily_rain if isinstance(x, (int, float))), 1)
            record_dataset_metadata(
                "Open-Meteo Meteorological Observations",
                "Open-Meteo / ECMWF",
                "https://open-meteo.com/",
                "Available",
                acquisition_date=today,
                spatial_resolution="9 km",
            )
    except Exception as exc:
        record_dataset_metadata(
            "Open-Meteo Meteorological Observations",
            "Open-Meteo",
            "https://open-meteo.com/",
            "Unavailable",
            quality_notes=str(exc),
        )

    try:
        m = requests.get(
            "https://marine-api.open-meteo.com/v1/marine?latitude=19.05&longitude=72.95"
            "&current=wave_height,sea_level_height_msl",
            timeout=10,
        )
        if m.ok:
            mj = m.json().get("current", {})
            result["wave_height_m"] = mj.get("wave_height")
            result["sea_level_msl_m"] = mj.get("sea_level_height_msl")
            record_dataset_metadata(
                "Open-Meteo Marine & Sea-Level Observations",
                "Open-Meteo Marine",
                "https://open-meteo.com/en/docs/marine-weather-api",
                "Available",
                acquisition_date=today,
                spatial_resolution="Coastal Grid",
            )
    except Exception as exc:
        record_dataset_metadata(
            "Open-Meteo Marine & Sea-Level Observations",
            "Open-Meteo Marine",
            "https://open-meteo.com/en/docs/marine-weather-api",
            "Unavailable",
            quality_notes=str(exc),
        )

    record_dataset_metadata(
        "Thane Creek In-Situ Water Quality Telemetry",
        "MPCB / CPCB Monitoring Stations",
        "https://mpcb.gov.in/",
        "Unavailable",
        quality_notes=result["water_quality_status"],
    )

    from database.db import get_connection
    import json
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO environmental_observations (
                recorded_date, source, temperature_c, precipitation_mm,
                wind_speed_kmh, wave_height_m, sea_level_msl_m,
                water_quality_status, raw_json, created_at
            ) VALUES (?, 'Open-Meteo Weather & Marine', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                today,
                result["temperature_c"],
                result["precipitation_mm"],
                result["wind_speed_kmh"],
                result["wave_height_m"],
                result["sea_level_msl_m"],
                result["water_quality_status"],
                json.dumps(result),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return result
