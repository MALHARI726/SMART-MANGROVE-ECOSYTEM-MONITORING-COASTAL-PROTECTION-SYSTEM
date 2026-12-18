"""SQLite database initialization and reusable query helpers for Thane Creek."""

import math
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import Config


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Open a SQLite connection configured with row dicts and foreign keys."""
    target = Path(db_path or Config.DATABASE_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Optional[str] = None) -> None:
    """Create database tables and seed initial Thane Creek reference dataset."""
    conn = get_connection(db_path)
    try:
        cursor = conn.cursor()

        cursor.executescript(
            """
            CREATE TABLE IF NOT EXISTS monitoring_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                year INTEGER NOT NULL UNIQUE,
                observation_date TEXT NOT NULL,
                total_coverage_km2 REAL NOT NULL,
                monitored_area_km2 REAL NOT NULL,
                area_lost_km2 REAL,
                area_gained_km2 REAL,
                stable_area_km2 REAL,
                protection_pct REAL,
                source_name TEXT NOT NULL,
                is_reference INTEGER NOT NULL DEFAULT 1,
                notes TEXT
            );

            CREATE TABLE IF NOT EXISTS monitoring_cells (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cell_id TEXT NOT NULL UNIQUE,
                sector_name TEXT NOT NULL,
                sub_zone TEXT NOT NULL,
                bank TEXT NOT NULL,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                coverage_km2 REAL NOT NULL,
                ndvi_2023 REAL,
                ndvi_2026 REAL,
                ndvi_delta REAL,
                erosion_exposure REAL,
                urban_pressure REAL,
                moisture_stress REAL,
                vulnerability_score REAL,
                risk_level TEXT NOT NULL,
                change_status TEXT NOT NULL,
                source_name TEXT NOT NULL,
                observation_date TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_code TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL,
                category TEXT NOT NULL,
                sector TEXT NOT NULL,
                location_detail TEXT NOT NULL,
                area_lost_km2 REAL NOT NULL,
                change_type TEXT NOT NULL,
                confidence_pct REAL NOT NULL,
                detected_date TEXT NOT NULL,
                description TEXT NOT NULL,
                ndvi_delta REAL,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                reviewed_by TEXT,
                reviewed_date TEXT,
                notes TEXT,
                data_source TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS verification_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                status TEXT NOT NULL,
                reviewer TEXT NOT NULL,
                comment TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (alert_id) REFERENCES alerts(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS environment_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                temperature_c REAL,
                humidity_pct REAL,
                rainfall_mm REAL,
                sea_level_m REAL,
                wave_height_m REAL,
                open_meteo_status TEXT NOT NULL,
                marine_status TEXT NOT NULL,
                copernicus_status TEXT NOT NULL,
                nasa_status TEXT NOT NULL,
                source_note TEXT NOT NULL,
                observed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS satellite_uploads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                file_type TEXT NOT NULL,
                mean_ndvi REAL,
                min_ndvi REAL,
                max_ndvi REAL,
                mangrove_pixel_pct REAL,
                valid_samples INTEGER,
                missing_samples INTEGER,
                summary TEXT NOT NULL,
                uploaded_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS generated_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL UNIQUE,
                report_type TEXT NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        # Seed only if tables are empty
        snapshot_count = cursor.execute(
            "SELECT COUNT(*) FROM monitoring_snapshots"
        ).fetchone()[0]
        if snapshot_count == 0:
            _seed_snapshots(cursor)

        cell_count = cursor.execute(
            "SELECT COUNT(*) FROM monitoring_cells"
        ).fetchone()[0]
        if cell_count == 0:
            _seed_monitoring_cells(cursor)

        alert_count = cursor.execute(
            "SELECT COUNT(*) FROM alerts"
        ).fetchone()[0]
        if alert_count == 0:
            _seed_alerts(cursor)

        env_count = cursor.execute(
            "SELECT COUNT(*) FROM environment_observations"
        ).fetchone()[0]
        if env_count == 0:
            cursor.execute(
                """
                INSERT INTO environment_observations (
                    temperature_c, humidity_pct, rainfall_mm, sea_level_m, wave_height_m,
                    open_meteo_status, marine_status, copernicus_status, nasa_status,
                    source_note, observed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    20.5,
                    68.0,
                    0.0,
                    0.82,
                    0.22,
                    "Reference Baseline",
                    "Reference Baseline",
                    "Reference Baseline",
                    "Reference Baseline",
                    "Initial baseline awaiting live Open-Meteo & Marine refresh.",
                    "2026-11-07T10:30:00Z",
                ),
            )

        conn.commit()
    finally:
        conn.close()


def _seed_snapshots(cursor: sqlite3.Cursor) -> None:
    """Insert historical Thane Creek mangrove coverage baselines (2020-2026)."""
    rows = [
        (2020, "2020-11-12", 57.6, 69.4, 2.40, 1.85, 55.75, 92.8, "Copernicus Sentinel-2 Reference Baseline", 1, "Post-monsoon baseline."),
        (2021, "2021-11-15", 62.2, 69.4, 1.92, 3.15, 59.05, 93.4, "Copernicus Sentinel-2 Reference Baseline", 1, "Recovery after coastal protection drive."),
        (2022, "2022-11-10", 56.1, 69.4, 3.10, 1.40, 54.70, 91.9, "Copernicus Sentinel-2 Reference Baseline", 1, "Localized creek-edge pressure observed."),
        (2023, "2023-11-18", 63.9, 69.4, 1.68, 2.94, 60.96, 94.0, "Copernicus Sentinel-2 Reference Baseline", 1, "Primary comparison baseline start."),
        (2024, "2024-11-14", 66.0, 69.4, 1.42, 3.52, 62.48, 94.5, "Copernicus Sentinel-2 Reference Baseline", 1, "Flamingo Sanctuary mudflat regeneration."),
        (2025, "2025-11-11", 65.5, 69.4, 1.84, 1.34, 64.16, 94.8, "Copernicus Sentinel-2 Reference Baseline", 1, "Minor northern edge decline offset by core stability."),
        (2026, "2026-11-07", 67.1, 69.4, 2.07, 5.16, 61.62, 95.1, "Copernicus Sentinel-2 Reference Baseline", 1, "Current reference baseline end (2023-2026 net change)."),
    ]
    cursor.executemany(
        """
        INSERT INTO monitoring_snapshots (
            year, observation_date, total_coverage_km2, monitored_area_km2,
            area_lost_km2, area_gained_km2, stable_area_km2, protection_pct,
            source_name, is_reference, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


def _seed_monitoring_cells(cursor: sqlite3.Cursor) -> None:
    """Create a Thane Creek spatial grid hugging the real curved west and east creek borders."""
    # Import inside function to avoid circular imports at module load
    from backend.map_generator import interpolate_shore_lng

    rows: List[tuple] = []
    num_lat = 28
    lat_start = 19.055
    lat_step = (19.186 - lat_start) / (num_lat - 1)

    for i in range(num_lat):
        lat = round(lat_start + i * lat_step, 5)
        west_edge = interpolate_shore_lng(lat, "west")
        east_edge = interpolate_shore_lng(lat, "east")
        creek_width = max(0.006, east_edge - west_edge)

        if lat >= 19.138:
            sector = "Northern Creek"
            west_zone = "Airoli / Mulund Marsh"
            east_zone = "Rabale / Ghansoli Eastern Fringe"
        elif lat >= 19.086:
            sector = "Central Creek"
            west_zone = "Kanjurmarg / Vikhroli West"
            east_zone = "Kopar Khairane / Vashi Marsh"
        else:
            sector = "Southern Creek"
            west_zone = "Trombay / Mahul Mudflats"
            east_zone = "Nerul / Belapur Estuary"

        for bank in ("west", "east"):
            if bank == "west":
                # Keep 3 concentric bands tucked cleanly inside the real western mangrove belt
                lng_positions = [
                    west_edge + creek_width * 0.08,
                    west_edge + creek_width * 0.21,
                    west_edge + creek_width * 0.34,
                ]
                sub_zone = west_zone
            else:
                # Keep 3 concentric bands tucked cleanly inside the real eastern mangrove belt
                lng_positions = [
                    east_edge - creek_width * 0.32,
                    east_edge - creek_width * 0.19,
                    east_edge - creek_width * 0.07,
                ]
                sub_zone = east_zone

            for j, raw_lng in enumerate(lng_positions):
                lng = round(raw_lng, 5)
                cell_id = f"TC-{bank[0].upper()}-{i:02d}-{j}"

                is_outer_urban_edge = (bank == "west" and j == 0) or (bank == "east" and j == 2)
                is_inner_channel = (bank == "west" and j == 2) or (bank == "east" and j == 0)

                seed_val = (i * 17 + j * 31 + (13 if bank == "east" else 3)) % 100

                if (lat > 19.14 and is_outer_urban_edge) or (
                    lat > 19.145 and j == 1 and seed_val > 40
                ) or (bank == "east" and 19.085 < lat < 19.132 and is_outer_urban_edge and seed_val > 25):
                    risk_level = "high"
                    change_status = "loss" if seed_val > 22 else "stable"
                    ndvi_2023 = round(0.56 + (seed_val % 15) * 0.008, 3)
                    ndvi_delta = round(-0.14 - (seed_val % 10) * 0.011, 3) if change_status == "loss" else round(-0.05, 3)
                    erosion = round(0.72 + (seed_val % 18) * 0.012, 2)
                    urban = round(0.76 + (seed_val % 14) * 0.014, 2)
                    moisture = round(0.62 + (seed_val % 12) * 0.015, 2)
                elif is_outer_urban_edge or (lat > 19.135 and seed_val > 48) or (
                    bank == "east" and lat < 19.075 and seed_val > 35
                ):
                    risk_level = "medium"
                    if seed_val % 9 == 0:
                        change_status = "loss"
                        ndvi_delta = round(-0.09 - (seed_val % 6) * 0.01, 3)
                    elif is_inner_channel and seed_val % 4 == 0:
                        change_status = "gain"
                        ndvi_delta = round(0.08 + (seed_val % 6) * 0.01, 3)
                    else:
                        change_status = "stable"
                        ndvi_delta = round(-0.02 + (seed_val % 5) * 0.008, 3)
                    ndvi_2023 = round(0.60 + (seed_val % 12) * 0.007, 3)
                    erosion = round(0.46 + (seed_val % 15) * 0.012, 2)
                    urban = round(0.50 + (seed_val % 18) * 0.011, 2)
                    moisture = round(0.44 + (seed_val % 12) * 0.012, 2)
                else:
                    risk_level = "low"
                    if (is_inner_channel and 19.065 < lat < 19.145 and seed_val % 3 != 0) or (
                        bank == "west" and 19.07 < lat < 19.115 and seed_val % 2 == 0
                    ):
                        change_status = "gain"
                        ndvi_delta = round(0.09 + (seed_val % 10) * 0.009, 3)
                    else:
                        change_status = "stable"
                        ndvi_delta = round(0.01 + (seed_val % 7) * 0.006, 3)
                    ndvi_2023 = round(0.64 + (seed_val % 14) * 0.007, 3)
                    erosion = round(0.18 + (seed_val % 14) * 0.011, 2)
                    urban = round(0.22 + (seed_val % 16) * 0.011, 2)
                    moisture = round(0.20 + (seed_val % 12) * 0.01, 2)

                if cell_id in ("TC-W-05-1", "TC-E-14-1"):
                    moisture = None

                ndvi_2026 = round(max(0.05, min(0.92, ndvi_2023 + ndvi_delta)), 3)
                components = [v for v in (erosion, urban, moisture) if v is not None]
                vuln_score = round((sum(components) / len(components)) * 100, 1) if components else None

                rows.append(
                    (
                        cell_id,
                        sector,
                        sub_zone,
                        bank,
                        lat,
                        lng,
                        0.41,
                        ndvi_2023,
                        ndvi_2026,
                        ndvi_delta,
                        erosion,
                        urban,
                        moisture,
                        vuln_score,
                        risk_level,
                        change_status,
                        "Copernicus Sentinel-2 Reference Baseline",
                        "2026-11-07",
                    )
                )

    cursor.executemany(
        """
        INSERT INTO monitoring_cells (
            cell_id, sector_name, sub_zone, bank, lat, lng, coverage_km2,
            ndvi_2023, ndvi_2026, ndvi_delta, erosion_exposure, urban_pressure,
            moisture_stress, vulnerability_score, risk_level, change_status,
            source_name, observation_date
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


def _seed_alerts(cursor: sqlite3.Cursor) -> None:
    """Seed the exact 5 Thane Creek environmental alerts shown in the reference views."""
    alerts = [
        (
            "ALERT-001",
            "Localized Mangrove Vegetation Decline",
            "High",
            "Verified",
            "Vegetation Decline",
            "Northern Creek",
            "Airoli / Mulund Marsh",
            0.78,
            "Mangrove Loss",
            93.7,
            "2026-11-07",
            "Persistent NDVI decline (-0.19) across adjacent eastern creek-edge cells between post-monsoon 2023 and 2026. [Reference Data]",
            -0.19,
            19.156,
            72.982,
            "Coastal Analyst",
            "2026-11-09",
            "Confirmed canopy loss along creek edge.",
            "Copernicus Sentinel-2 Reference Baseline",
            "2026-11-07T08:15:00Z",
        ),
        (
            "ALERT-002",
            "Localized Mangrove Vegetation Decline",
            "High",
            "Pending",
            "Vegetation Decline",
            "Central Creek",
            "Kanjurmarg / Vikhroli West",
            0.78,
            "Mangrove Loss",
            91.4,
            "2026-11-07",
            "Sustained canopy thinning (-0.17 NDVI) detected along the western urban-adjacent buffer near Kanjurmarg wetlands. [Reference Data]",
            -0.17,
            19.118,
            72.958,
            None,
            None,
            "",
            "Copernicus Sentinel-2 Reference Baseline",
            "2026-11-07T08:30:00Z",
        ),
        (
            "ALERT-003",
            "Creek Edge Encroachment Watch",
            "High",
            "Pending",
            "Encroachment",
            "Northern Creek",
            "Rabale / Ghansoli Eastern Fringe",
            0.29,
            "Encroachment Watch",
            88.2,
            "2026-11-05",
            "Linear edge retreat and reduced moisture index observed along the eastern creek fringe near Rabale–Ghansoli. [Reference Data]",
            -0.15,
            19.138,
            72.9875,
            None,
            None,
            "",
            "Copernicus Sentinel-2 Reference Baseline",
            "2026-11-05T11:20:00Z",
        ),
        (
            "ALERT-004",
            "Localized Mangrove Vegetation Decline",
            "Medium",
            "Pending",
            "Vegetation Decline",
            "Southern Creek",
            "Nerul / Belapur Estuary",
            0.22,
            "Mangrove Loss",
            79.6,
            "2026-11-07",
            "Moderate seasonal decline (-0.11 NDVI) near southern tidal inlet; field verification recommended before restoration action. [Reference Data]",
            -0.11,
            19.056,
            72.989,
            None,
            None,
            "",
            "Copernicus Sentinel-2 Reference Baseline",
            "2026-11-07T09:05:00Z",
        ),
        (
            "ALERT-005",
            "Localized Mangrove Vegetation Decline",
            "Low",
            "Pending",
            "Canopy Stress",
            "Central Creek",
            "Thane Creek Flamingo Sanctuary Core (Vikhroli)",
            0.16,
            "Canopy Stress",
            68.5,
            "2026-11-07",
            "Minor localized canopy moisture fluctuation (-0.07 NDVI) inside the protected sanctuary buffer; monitor next acquisition. [Reference Data]",
            -0.07,
            19.098,
            72.957,
            None,
            None,
            "",
            "Copernicus Sentinel-2 Reference Baseline",
            "2026-11-07T09:40:00Z",
        ),
    ]

    cursor.executemany(
        """
        INSERT INTO alerts (
            alert_code, title, severity, status, category, sector, location_detail,
            area_lost_km2, change_type, confidence_pct, detected_date, description,
            ndvi_delta, lat, lng, reviewed_by, reviewed_date, notes, data_source, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        alerts,
    )

    # Seed initial verification log entry for ALERT-001
    first_alert_id = cursor.execute(
        "SELECT id FROM alerts WHERE alert_code = 'ALERT-001'"
    ).fetchone()[0]
    cursor.execute(
        """
        INSERT INTO verification_logs (alert_id, action, status, reviewer, comment, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            first_alert_id,
            "verify",
            "Verified",
            "Coastal Analyst",
            "Confirmed canopy loss along creek edge.",
            "2026-11-09T14:12:00Z",
        ),
    )


def fetch_all(query: str, params: tuple = ()) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def fetch_one(query: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute(query, params).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def execute_write(query: str, params: tuple = ()) -> int:
    conn = get_connection()
    try:
        cursor = conn.execute(query, params)
        conn.commit()
        return int(cursor.lastrowid or 0)
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Database initialized at {Config.DATABASE_PATH} ({datetime.utcnow().isoformat()}Z)")
