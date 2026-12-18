"""Environmental data collector for Thane Creek using Open-Meteo & Marine APIs."""

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from config import Config
from database import execute_write, fetch_one


def _http_get_json(url: str, params: Dict[str, Any], timeout: int = 5) -> Optional[Dict[str, Any]]:
    """Fetch JSON over HTTPS with strict timeout and graceful failure handling."""
    query = urllib.parse.urlencode(params)
    full_url = f"{url}?{query}"
    req = urllib.request.Request(
        full_url,
        headers={"User-Agent": "SmartMangroveMonitoring/1.0 (Thane Creek Monitor)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, OSError):
        return None
    return None


def get_latest_environment() -> Dict[str, Any]:
    """Return the most recent environmental observation stored in SQLite."""
    row = fetch_one(
        "SELECT * FROM environment_observations ORDER BY id DESC LIMIT 1"
    )
    if not row:
        return {
            "temperature_c": None,
            "humidity_pct": None,
            "rainfall_mm": None,
            "sea_level_m": None,
            "wave_height_m": None,
            "open_meteo_status": "Unavailable",
            "marine_status": "Unavailable",
            "copernicus_status": "Reference Baseline",
            "nasa_status": "Reference Baseline",
            "source_note": "No environmental observations recorded yet.",
            "observed_at": None,
        }
    return row


def refresh_live_environment() -> Dict[str, Any]:
    """Fetch real-time weather and marine telemetry for Thane Creek and store in SQLite."""
    weather_payload = _http_get_json(
        Config.OPEN_METEO_WEATHER_URL,
        {
            "latitude": Config.SITE_CENTER_LAT,
            "longitude": Config.SITE_CENTER_LNG,
            "current": "temperature_2m,relative_humidity_2m,rain",
            "timezone": "Asia/Kolkata",
        },
        timeout=Config.REQUEST_TIMEOUT_SECONDS,
    )

    marine_payload = _http_get_json(
        Config.OPEN_METEO_MARINE_URL,
        {
            "latitude": Config.MARINE_LAT,
            "longitude": Config.MARINE_LNG,
            "current": "wave_height,sea_level_height_msl",
            "timezone": "Asia/Kolkata",
        },
        timeout=Config.REQUEST_TIMEOUT_SECONDS,
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    temp_c = None
    humidity_pct = None
    rain_mm = None
    open_meteo_status = "Unavailable"
    if weather_payload and isinstance(weather_payload.get("current"), dict):
        current_w = weather_payload["current"]
        temp_c = current_w.get("temperature_2m")
        humidity_pct = current_w.get("relative_humidity_2m")
        rain_mm = current_w.get("rain")
        if temp_c is not None or rain_mm is not None:
            open_meteo_status = "Live"

    sea_level_m = None
    wave_height_m = None
    marine_status = "Unavailable"
    if marine_payload and isinstance(marine_payload.get("current"), dict):
        current_m = marine_payload["current"]
        sea_level_m = current_m.get("sea_level_height_msl")
        wave_height_m = current_m.get("wave_height")
        if sea_level_m is not None or wave_height_m is not None:
            marine_status = "Live"

    # Keep Copernicus / NASA honestly labeled as Reference Baseline unless authenticated APIs are wired
    copernicus_status = "Reference Baseline"
    nasa_status = "Reference Baseline"

    notes = []
    if open_meteo_status == "Live":
        notes.append("Open-Meteo live weather fetched for Thane Creek.")
    else:
        notes.append("Open-Meteo live weather unavailable.")
    if marine_status == "Live":
        notes.append("Open-Meteo Marine sea level/wave fetched.")
    else:
        notes.append("Open-Meteo Marine unavailable.")
    notes.append("Sentinel-2 imagery uses stored reference baselines.")

    # Never overwrite valid prior values silently with misleading zeros; preserve NULL if missing
    row_id = execute_write(
        """
        INSERT INTO environment_observations (
            temperature_c, humidity_pct, rainfall_mm, sea_level_m, wave_height_m,
            open_meteo_status, marine_status, copernicus_status, nasa_status,
            source_note, observed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            temp_c,
            humidity_pct,
            rain_mm,
            sea_level_m,
            wave_height_m,
            open_meteo_status,
            marine_status,
            copernicus_status,
            nasa_status,
            " ".join(notes),
            now_iso,
        ),
    )

    saved = fetch_one(
        "SELECT * FROM environment_observations WHERE id = ?", (row_id,)
    )
    return saved or get_latest_environment()
