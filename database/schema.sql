PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS dataset_metadata (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_key TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    provider TEXT NOT NULL,
    status TEXT NOT NULL, -- 'Available' | 'Data Unavailable'
    endpoint TEXT NOT NULL,
    resolution TEXT,
    coverage_period TEXT,
    details TEXT,
    last_checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS satellite_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scene_id TEXT UNIQUE NOT NULL,
    collection TEXT NOT NULL,
    observation_date TEXT NOT NULL,
    year INTEGER NOT NULL,
    cloud_cover REAL NOT NULL,
    mgrs_tile TEXT,
    bbox_json TEXT NOT NULL,
    red_href TEXT,
    nir_href TEXT,
    green_href TEXT,
    blue_href TEXT,
    scl_href TEXT,
    thumbnail_href TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mangrove_analysis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    observation_date TEXT UNIQUE NOT NULL,
    year INTEGER NOT NULL,
    scene_id TEXT NOT NULL,
    total_coverage_km2 REAL NOT NULL,
    worldcover_baseline_km2 REAL,
    mean_ndvi REAL NOT NULL,
    mean_ndwi REAL,
    dense_canopy_km2 REAL,
    sparse_canopy_km2 REAL,
    image_path TEXT,
    extent_geojson_path TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS change_detection (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    before_date TEXT NOT NULL,
    after_date TEXT NOT NULL,
    before_scene_id TEXT NOT NULL,
    after_scene_id TEXT NOT NULL,
    before_coverage_km2 REAL NOT NULL,
    after_coverage_km2 REAL NOT NULL,
    loss_km2 REAL NOT NULL,
    gain_km2 REAL NOT NULL,
    stable_km2 REAL NOT NULL,
    net_change_km2 REAL NOT NULL,
    net_change_pct REAL NOT NULL,
    before_image_path TEXT NOT NULL,
    after_image_path TEXT NOT NULL,
    change_map_path TEXT NOT NULL,
    change_geojson_path TEXT,
    insights_json TEXT NOT NULL,
    sector_stats_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(before_date, after_date)
);

CREATE TABLE IF NOT EXISTS vulnerability_analysis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_date TEXT NOT NULL,
    total_area_km2 REAL NOT NULL,
    low_risk_km2 REAL NOT NULL,
    medium_risk_km2 REAL NOT NULL,
    high_risk_km2 REAL NOT NULL,
    low_risk_pct REAL NOT NULL,
    medium_risk_pct REAL NOT NULL,
    high_risk_pct REAL NOT NULL,
    overall_score REAL NOT NULL,
    grid_geojson_path TEXT NOT NULL,
    factors_json TEXT NOT NULL,
    recommendations_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_code TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    severity TEXT NOT NULL, -- 'Low' | 'Medium' | 'High'
    description TEXT NOT NULL,
    location TEXT NOT NULL,
    sector_name TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    area_change_km2 REAL NOT NULL,
    change_type TEXT NOT NULL,
    confidence_pct REAL NOT NULL,
    detection_date TEXT NOT NULL,
    before_year INTEGER NOT NULL,
    after_year INTEGER NOT NULL,
    before_image_path TEXT,
    after_image_path TEXT,
    status TEXT NOT NULL DEFAULT 'Pending', -- 'Pending' | 'Verified' | 'Rejected'
    notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS verification_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER NOT NULL,
    previous_status TEXT NOT NULL,
    new_status TEXT NOT NULL,
    analyst_notes TEXT,
    verified_at TEXT NOT NULL,
    FOREIGN KEY (alert_id) REFERENCES alerts(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS environmental_conditions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at TEXT NOT NULL,
    temperature_c REAL,
    sea_level_m REAL,
    wave_height_m REAL,
    rain_mm REAL,
    nasa_power_temp_c REAL,
    nasa_power_precip_mm REAL,
    source_status_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_code TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    report_format TEXT NOT NULL, -- 'PDF' | 'CSV'
    before_date TEXT NOT NULL,
    after_date TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
