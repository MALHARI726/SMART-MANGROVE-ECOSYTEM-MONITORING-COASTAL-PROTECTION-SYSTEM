import sqlite3
from pathlib import Path
from typing import Optional
from config import Config
from .demo_data import seed_demo_data, seed_study_areas


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    target = Path(db_path) if db_path else Config.DATABASE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def _ensure_satellite_columns(conn: sqlite3.Connection) -> None:
    """Safely adds Sentinel-2 change detection columns to existing satellite_analyses table."""
    existing_cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(satellite_analyses)").fetchall()
    }
    required_cols = {
        "previous_year": "INTEGER",
        "current_year": "INTEGER",
        "previous_acquisition_date": "TEXT",
        "current_acquisition_date": "TEXT",
        "ndvi_stats_json": "TEXT",
        "ndwi_stats_json": "TEXT",
        "nbr_stats_json": "TEXT",
        "potential_loss_ha": "REAL",
        "potential_gain_ha": "REAL",
        "investigation_ha": "REAL",
        "analysed_area_ha": "REAL",
        "total_study_area_ha": "REAL",
        "has_reference_dataset": "INTEGER DEFAULT 0",
        "classification_scope": "TEXT",
        "processing_status": "TEXT DEFAULT 'Completed'",
        "error_message": "TEXT",
        "raster_paths_json": "TEXT",
        "bounds_json": "TEXT",
        "created_at": "TEXT",
    }
    for col_name, col_type in required_cols.items():
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE satellite_analyses ADD COLUMN {col_name} {col_type}")


def init_db(db_path: Optional[Path] = None) -> None:
    conn = get_connection(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS study_areas (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                region TEXT NOT NULL,
                country TEXT NOT NULL,
                center_lat REAL NOT NULL,
                center_lng REAL NOT NULL,
                zoom INTEGER NOT NULL DEFAULT 12,
                bbox_json TEXT NOT NULL,
                baseline_area_ha REAL NOT NULL,
                boundary_geojson TEXT NOT NULL,
                mangrove_baseline_geojson TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS satellite_analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data_mode TEXT NOT NULL CHECK (data_mode IN ('DEMO', 'LIVE')),
                study_area_id TEXT NOT NULL REFERENCES study_areas(id),
                satellite_source TEXT NOT NULL,
                analysis_type TEXT NOT NULL,
                earlier_start TEXT NOT NULL,
                earlier_end TEXT NOT NULL,
                later_start TEXT NOT NULL,
                later_end TEXT NOT NULL,
                total_area_ha REAL NOT NULL,
                healthy_area_ha REAL,
                coverage_pct REAL NOT NULL,
                gain_ha REAL NOT NULL,
                loss_ha REAL NOT NULL,
                degradation_ha REAL NOT NULL,
                no_change_ha REAL NOT NULL,
                change_pct REAL NOT NULL,
                ndvi_earlier REAL,
                ndvi_later REAL,
                ndwi_earlier REAL,
                ndwi_later REAL,
                nbr_earlier REAL,
                nbr_later REAL,
                image_count INTEGER NOT NULL,
                cloud_cover_pct REAL,
                source_label TEXT NOT NULL,
                classification_label TEXT NOT NULL,
                quality_note TEXT NOT NULL,
                polygons_geojson TEXT NOT NULL,
                history_json TEXT NOT NULL,
                observation_period TEXT NOT NULL,
                processed_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_sat_mode_area
                ON satellite_analyses(data_mode, study_area_id, processed_at DESC);

            CREATE TABLE IF NOT EXISTS vulnerability_assessments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data_mode TEXT NOT NULL CHECK (data_mode IN ('DEMO', 'LIVE')),
                study_area_id TEXT NOT NULL REFERENCES study_areas(id),
                zone_name TEXT NOT NULL,
                sector_code TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                geometry_geojson TEXT NOT NULL,
                score REAL,
                category TEXT NOT NULL,
                data_completeness_pct REAL NOT NULL,
                indicators_json TEXT NOT NULL,
                excluded_json TEXT NOT NULL,
                confidence_note TEXT NOT NULL,
                source_label TEXT NOT NULL,
                classification_label TEXT NOT NULL,
                assessed_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_vuln_mode_area
                ON vulnerability_assessments(data_mode, study_area_id, assessed_at DESC);

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_code TEXT NOT NULL,
                data_mode TEXT NOT NULL CHECK (data_mode IN ('DEMO', 'LIVE')),
                study_area_id TEXT NOT NULL REFERENCES study_areas(id),
                analysis_id INTEGER REFERENCES satellite_analyses(id) ON DELETE SET NULL,
                vulnerability_id INTEGER REFERENCES vulnerability_assessments(id) ON DELETE SET NULL,
                location TEXT NOT NULL,
                sector TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                severity TEXT NOT NULL CHECK (severity IN ('Low', 'Medium', 'High')),
                description TEXT NOT NULL,
                reason TEXT NOT NULL,
                source_label TEXT NOT NULL,
                classification_label TEXT NOT NULL,
                review_status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (review_status IN ('Pending', 'Verified', 'Rejected', 'Needs Inspection')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(data_mode, study_area_id, sector, reason)
            );

            CREATE INDEX IF NOT EXISTS idx_alerts_mode_area
                ON alerts(data_mode, study_area_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS expert_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_id INTEGER NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
                data_mode TEXT NOT NULL CHECK (data_mode IN ('DEMO', 'LIVE')),
                reviewer_name TEXT NOT NULL,
                previous_status TEXT NOT NULL,
                new_status TEXT NOT NULL,
                comment TEXT NOT NULL,
                reviewed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS field_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_code TEXT NOT NULL,
                data_mode TEXT NOT NULL CHECK (data_mode IN ('DEMO', 'LIVE')),
                study_area_id TEXT NOT NULL REFERENCES study_areas(id),
                location TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                issue_type TEXT NOT NULL,
                description TEXT NOT NULL,
                photo_filename TEXT,
                photo_url TEXT,
                review_status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (review_status IN ('Pending', 'Verified', 'Rejected', 'Needs Inspection')),
                reviewer_comment TEXT,
                source_label TEXT NOT NULL,
                classification_label TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_reports_mode_area
                ON field_reports(data_mode, study_area_id, created_at DESC);
            """
        )

        _ensure_satellite_columns(conn)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (2, datetime('now'))"
        )
        seed_study_areas(conn)
        cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM satellite_analyses WHERE data_mode = 'DEMO'"
        ).fetchone()["cnt"]
        cnt_cd = conn.execute(
            "SELECT COUNT(*) AS cnt FROM satellite_analyses WHERE data_mode = 'LIVE' AND current_year = 2025"
        ).fetchone()["cnt"]
        legacy_vuln = conn.execute(
            "SELECT COUNT(*) AS cnt FROM vulnerability_assessments WHERE confidence_note = 'All risk indicators available.'"
        ).fetchone()["cnt"]
        if cnt == 0 or cnt_cd == 0 or legacy_vuln > 0:
            conn.execute("DELETE FROM expert_reviews WHERE data_mode IN ('DEMO', 'LIVE')")
            conn.execute("DELETE FROM alerts WHERE data_mode IN ('DEMO', 'LIVE')")
            conn.execute("DELETE FROM field_reports WHERE data_mode = 'DEMO'")
            conn.execute("DELETE FROM vulnerability_assessments WHERE data_mode = 'DEMO'")
            conn.execute("DELETE FROM satellite_analyses WHERE data_mode IN ('DEMO', 'LIVE')")
            seed_demo_data(conn)
        conn.commit()
    finally:
        conn.close()


def reset_demo_data(db_path: Optional[Path] = None) -> None:
    """Restores the Thane Creek baseline and demo change detection dataset."""
    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN;")
        conn.execute("DELETE FROM expert_reviews WHERE data_mode IN ('DEMO', 'LIVE')")
        conn.execute("DELETE FROM alerts WHERE data_mode IN ('DEMO', 'LIVE')")
        conn.execute("DELETE FROM field_reports WHERE data_mode = 'DEMO'")
        conn.execute("DELETE FROM vulnerability_assessments WHERE data_mode = 'DEMO'")
        conn.execute("DELETE FROM satellite_analyses WHERE data_mode IN ('DEMO', 'LIVE')")
        seed_demo_data(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
