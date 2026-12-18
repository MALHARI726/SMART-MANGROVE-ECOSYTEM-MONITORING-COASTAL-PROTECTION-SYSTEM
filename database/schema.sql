PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS dataset_metadata (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_name TEXT NOT NULL UNIQUE,
    provider TEXT NOT NULL,
    acquisition_date TEXT,
    spatial_resolution TEXT,
    source_url TEXT NOT NULL,
    processing_date TEXT,
    status TEXT NOT NULL,
    quality_notes TEXT
);

CREATE TABLE IF NOT EXISTS satellite_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    observation_date TEXT NOT NULL,
    observation_year INTEGER,
    product_id TEXT NOT NULL UNIQUE,
    platform TEXT,
    cloud_percentage REAL,
    processing_baseline TEXT,
    image_path TEXT,
    visual_path TEXT,
    bbox TEXT,
    processing_status TEXT NOT NULL,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS mangrove_analysis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    observation_id INTEGER NOT NULL UNIQUE,
    total_area REAL NOT NULL,
    ndvi_mean REAL NOT NULL,
    ndmi_mean REAL NOT NULL,
    valid_pixel_ratio REAL,
    baseline_source TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (observation_id) REFERENCES satellite_observations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS change_detection (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    earlier_observation INTEGER NOT NULL,
    later_observation INTEGER NOT NULL,
    loss_area REAL NOT NULL,
    gain_area REAL NOT NULL,
    stable_area REAL NOT NULL,
    percentage_change REAL NOT NULL,
    ndvi_delta REAL,
    ndmi_delta REAL,
    output_path TEXT,
    before_image_path TEXT,
    after_image_path TEXT,
    sector_summary TEXT,
    insights_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (earlier_observation) REFERENCES satellite_observations(id) ON DELETE CASCADE,
    FOREIGN KEY (later_observation) REFERENCES satellite_observations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS vulnerability_analysis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_date TEXT NOT NULL,
    low_risk_area REAL NOT NULL,
    medium_risk_area REAL NOT NULL,
    high_risk_area REAL NOT NULL,
    total_analysed_area REAL,
    methodology TEXT NOT NULL,
    indicators_json TEXT,
    factors_json TEXT,
    insights_json TEXT,
    recommendations_json TEXT,
    output_path TEXT,
    geojson_path TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_code TEXT UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('High', 'Medium', 'Low')),
    location TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    area_change_km2 REAL,
    change_type TEXT,
    model_confidence REAL,
    detection_date TEXT NOT NULL,
    related_dataset TEXT,
    evidence_reference TEXT NOT NULL,
    before_image_path TEXT,
    after_image_path TEXT,
    change_boundary_geojson TEXT,
    status TEXT NOT NULL CHECK (status IN ('Pending', 'Under Review', 'Verified', 'Rejected', 'Resolved')),
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS verification (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER NOT NULL,
    verification_status TEXT NOT NULL CHECK (verification_status IN ('Pending', 'Under Review', 'Verified', 'Rejected', 'Resolved')),
    notes TEXT,
    analyst_name TEXT DEFAULT 'GIS Verification Analyst',
    verified_at TEXT NOT NULL,
    FOREIGN KEY (alert_id) REFERENCES alerts(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS environmental_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_date TEXT NOT NULL,
    source TEXT NOT NULL,
    temperature_c REAL,
    precipitation_mm REAL,
    wind_speed_kmh REAL,
    wave_height_m REAL,
    sea_level_msl_m REAL,
    water_quality_status TEXT,
    raw_json TEXT,
    created_at TEXT NOT NULL
);
