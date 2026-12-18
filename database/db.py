import sqlite3
from pathlib import Path
from config import Config

_MIGRATION_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "satellite_observations": [
        ("observation_year", "INTEGER"),
        ("platform", "TEXT"),
        ("processing_baseline", "TEXT"),
        ("visual_path", "TEXT"),
        ("bbox", "TEXT"),
        ("created_at", "TEXT"),
    ],
    "mangrove_analysis": [
        ("valid_pixel_ratio", "REAL"),
        ("baseline_source", "TEXT"),
    ],
    "change_detection": [
        ("ndvi_delta", "REAL"),
        ("ndmi_delta", "REAL"),
        ("before_image_path", "TEXT"),
        ("after_image_path", "TEXT"),
        ("sector_summary", "TEXT"),
        ("insights_json", "TEXT"),
    ],
    "vulnerability_analysis": [
        ("total_analysed_area", "REAL"),
        ("indicators_json", "TEXT"),
        ("factors_json", "TEXT"),
        ("insights_json", "TEXT"),
        ("recommendations_json", "TEXT"),
        ("geojson_path", "TEXT"),
        ("created_at", "TEXT"),
    ],
    "alerts": [
        ("alert_code", "TEXT"),
        ("latitude", "REAL"),
        ("longitude", "REAL"),
        ("area_change_km2", "REAL"),
        ("change_type", "TEXT"),
        ("model_confidence", "REAL"),
        ("related_dataset", "TEXT"),
        ("before_image_path", "TEXT"),
        ("after_image_path", "TEXT"),
        ("change_boundary_geojson", "TEXT"),
        ("created_at", "TEXT"),
    ],
    "verification": [
        ("analyst_name", "TEXT DEFAULT 'GIS Verification Analyst'"),
    ],
}


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    Config.ensure_directories()
    target = db_path or Config.DB_PATH
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | None = None) -> None:
    schema_path = Path(__file__).resolve().parent / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")
    conn = get_connection(db_path)
    try:
        conn.executescript(schema_sql)
        for table, columns in _MIGRATION_COLUMNS.items():
            existing = {
                row["name"]
                for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
            }
            for col_name, col_type in columns:
                if col_name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")
        conn.commit()
    finally:
        conn.close()
