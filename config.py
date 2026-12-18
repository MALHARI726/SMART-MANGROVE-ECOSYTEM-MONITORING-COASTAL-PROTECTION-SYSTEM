import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", os.urandom(24).hex())
    BASE_DIR = BASE_DIR
    DATA_DIR = Path(os.getenv("DATA_DOWNLOAD_DIRECTORY", str(BASE_DIR / "data")))
    BOUNDARIES_DIR = DATA_DIR / "boundaries"
    SATELLITE_DIR = DATA_DIR / "satellite"
    MANGROVE_EXTENT_DIR = DATA_DIR / "mangrove_extent"
    LANDCOVER_DIR = DATA_DIR / "landcover"
    ENVIRONMENTAL_DIR = DATA_DIR / "environmental"
    PROCESSED_DIR = DATA_DIR / "processed"
    METADATA_DIR = DATA_DIR / "metadata"
    STATIC_MAPS_DIR = BASE_DIR / "static" / "maps"
    PROCESSED_LAYERS_DIR = STATIC_MAPS_DIR / "processed_layers"
    THUMBNAILS_DIR = STATIC_MAPS_DIR / "thumbnails"
    DB_PATH = DATA_DIR / "mangrove_monitoring.db"

    COPERNICUS_CLIENT_ID = os.getenv("COPERNICUS_CLIENT_ID", "")
    COPERNICUS_CLIENT_SECRET = os.getenv("COPERNICUS_CLIENT_SECRET", "")
    COPERNICUS_TOKEN_URL = os.getenv(
        "COPERNICUS_TOKEN_URL",
        "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token",
    )
    COPERNICUS_CATALOGUE_URL = os.getenv(
        "COPERNICUS_CATALOGUE_URL",
        "https://catalogue.dataspace.copernicus.eu/stac/search",
    )
    PLANETARY_COMPUTER_STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
    PLANETARY_COMPUTER_DATA_URL = "https://planetarycomputer.microsoft.com/api/data/v1"

    # Official Thane Creek Study Corridor (Maharashtra, India)
    THANE_CREEK_BBOX = (72.915, 19.015, 73.045, 19.215)
    THANE_CREEK_CENTER = (19.115, 72.978)

    @classmethod
    def ensure_directories(cls):
        for d in [
            cls.DATA_DIR,
            cls.BOUNDARIES_DIR,
            cls.SATELLITE_DIR,
            cls.MANGROVE_EXTENT_DIR,
            cls.LANDCOVER_DIR,
            cls.ENVIRONMENTAL_DIR,
            cls.PROCESSED_DIR,
            cls.METADATA_DIR,
            cls.PROCESSED_LAYERS_DIR,
            cls.THUMBNAILS_DIR,
        ]:
            d.mkdir(parents=True, exist_ok=True)
