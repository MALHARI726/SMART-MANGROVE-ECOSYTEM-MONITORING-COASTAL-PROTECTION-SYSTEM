import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*_args, **_kwargs):
        return False

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", os.urandom(32).hex())
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    PORT = int(os.getenv("PORT", "5000"))

    DATA_DIR = BASE_DIR / "data"
    UPLOAD_FOLDER = DATA_DIR / "uploads"
    DATABASE_PATH = DATA_DIR / "mangrove_monitoring.db"
    MAPS_DIR = BASE_DIR / "static" / "maps"
    ANALYSIS_DIR = BASE_DIR / "static" / "analysis"

    # Copernicus Data Space Ecosystem (CDSE) credentials — NO Google Earth Engine
    COPERNICUS_CLIENT_ID = os.getenv("COPERNICUS_CLIENT_ID", "")
    COPERNICUS_CLIENT_SECRET = os.getenv("COPERNICUS_CLIENT_SECRET", "")
    COPERNICUS_USERNAME = os.getenv("COPERNICUS_USERNAME", "")
    COPERNICUS_PASSWORD = os.getenv("COPERNICUS_PASSWORD", "")
    SENTINEL_MAX_CLOUD_PCT = float(os.getenv("SENTINEL_MAX_CLOUD_PCT", "25"))

    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB upload cap
    ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}

    @classmethod
    def ensure_directories(cls) -> None:
        for folder in (cls.DATA_DIR, cls.UPLOAD_FOLDER, cls.MAPS_DIR, cls.ANALYSIS_DIR):
            folder.mkdir(parents=True, exist_ok=True)
