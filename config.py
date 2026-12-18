import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Application configuration loaded from environment variables."""

    BASE_DIR = BASE_DIR
    APP_NAME = "Smart Mangrove Monitoring"
    APP_SUBTITLE = "Protect • Monitor • Restore"
    SECRET_KEY = os.getenv("SECRET_KEY", os.urandom(32).hex())
    PORT = int(os.getenv("PORT", "3000"))
    HOST = os.getenv("HOST", "0.0.0.0")
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    DATA_DIR = BASE_DIR / "data"
    REPORTS_DIR = BASE_DIR / "reports"
    GENERATED_IMG_DIR = BASE_DIR / "static" / "images" / "generated"
    DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(DATA_DIR / "mangrove.db")))

    # Thane Creek, Maharashtra, India study area bounding box (WGS84)
    STUDY_AREA_NAME = "Thane Creek, Maharashtra, India"
    THANE_CREEK_BBOX = (72.920, 19.015, 73.035, 19.215)  # (min_lon, min_lat, max_lon, max_lat)
    MAP_CENTER = (19.115, 72.978)
    MAP_ZOOM = 12

    # Real Dataset Endpoints
    SENTINEL_STAC_URL = os.getenv(
        "SENTINEL_STAC_URL",
        "https://earth-search.aws.element84.com/v1/search",
    )
    ESA_WORLDCOVER_2021_COG = os.getenv(
        "ESA_WORLDCOVER_2021_COG",
        "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N18E072_Map.tif",
    )
    ESA_WORLDCOVER_2020_COG = os.getenv(
        "ESA_WORLDCOVER_2020_COG",
        "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v100/2020/map/ESA_WorldCover_10m_2020_v100_N18E072_Map.tif",
    )
    GMW_API_URL = os.getenv(
        "GMW_API_URL",
        "https://api.globalmangrovewatch.org/v2/locations",
    )
    GMW_ZENODO_URL = os.getenv(
        "GMW_ZENODO_URL",
        "https://zenodo.org/api/records/6894273",
    )
    NASA_CMR_URL = os.getenv(
        "NASA_CMR_URL",
        "https://cmr.earthdata.nasa.gov/search/collections.json",
    )
    NASA_POWER_URL = os.getenv(
        "NASA_POWER_URL",
        "https://power.larc.nasa.gov/api/temporal/daily/point",
    )
    OPEN_METEO_WEATHER_URL = os.getenv(
        "OPEN_METEO_WEATHER_URL",
        "https://api.open-meteo.com/v1/forecast",
    )
    OPEN_METEO_MARINE_URL = os.getenv(
        "OPEN_METEO_MARINE_URL",
        "https://marine-api.open-meteo.com/v1/marine",
    )

    # Processing parameters
    NDVI_MANGROVE_THRESHOLD = float(os.getenv("NDVI_MANGROVE_THRESHOLD", "0.34"))
    NDVI_CHANGE_THRESHOLD = float(os.getenv("NDVI_CHANGE_THRESHOLD", "0.10"))
    ALERT_LOSS_THRESHOLD_KM2 = float(os.getenv("ALERT_LOSS_THRESHOLD_KM2", "0.10"))
    REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "15"))
