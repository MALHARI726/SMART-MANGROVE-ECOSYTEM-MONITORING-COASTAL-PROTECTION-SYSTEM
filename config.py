"""Configuration settings for the Smart Mangrove Ecosystem Monitoring system."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
DATABASE_PATH = DATABASE_DIR / "mangrove.db"
UPLOAD_DIR = BASE_DIR / "uploads"
REPORTS_DIR = BASE_DIR / "reports"

# Ensure required runtime directories exist
for directory in (DATABASE_DIR, UPLOAD_DIR, REPORTS_DIR):
    directory.mkdir(parents=True, exist_ok=True)


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "thane-creek-mangrove-monitor-dev")
    DATABASE_PATH = str(DATABASE_PATH)
    UPLOAD_FOLDER = str(UPLOAD_DIR)
    REPORTS_FOLDER = str(REPORTS_DIR)
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # 25 MB upload limit
    ALLOWED_EXTENSIONS = {"tif", "tiff", "csv", "json"}

    # Geographic focus: Thane Creek, Maharashtra, India
    SITE_NAME = "Thane Creek, Maharashtra, India"
    SITE_CENTER_LAT = 19.115
    SITE_CENTER_LNG = 72.974
    SITE_DEFAULT_ZOOM = 12
    MARINE_LAT = 19.04
    MARINE_LNG = 72.97

    # Reference monitoring period displayed on overview
    DISPLAY_DATE = "Dec 19, 2026"
    BASELINE_START = "2023-11-18"
    BASELINE_END = "2026-11-07"

    # External open APIs (gracefully handled when unavailable)
    OPEN_METEO_WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
    OPEN_METEO_MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
    REQUEST_TIMEOUT_SECONDS = 5
