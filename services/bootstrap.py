from database.db import db_session, init_db
from services.change_detection_service import get_latest_change_detection, run_change_detection
from services.environment_service import check_and_record_datasets, fetch_live_coastal_conditions
from services.satellite_service import (
    ensure_worldcover_reference,
    get_available_observations,
    process_sentinel_scene,
    search_sentinel_scenes,
)
from services.vulnerability_service import compute_vulnerability_analysis, get_latest_vulnerability
from utils.logger import setup_logger

logger = setup_logger()


def ensure_initialized(process_all_years: bool = False) -> None:
    """Initialize SQLite schema and ensure real processed Thane Creek data exists."""
    init_db()
    ensure_worldcover_reference()

    obs = get_available_observations()
    if not obs:
        logger.info("Querying Copernicus Sentinel-2 STAC for 2020–2026 Thane Creek scenes...")
        search_sentinel_scenes(list(range(2020, 2027)))
        obs = get_available_observations()

    # Ensure dataset metadata & live coastal conditions exist
    check_and_record_datasets()
    fetch_live_coastal_conditions()

    # Process Sentinel-2 scenes into SQLite mangrove_analysis
    with db_session() as conn:
        analyzed_dates = {
            r["observation_date"]
            for r in conn.execute("SELECT observation_date FROM mangrove_analysis").fetchall()
        }

    target_obs = obs if process_all_years else (
        [obs[0], obs[-1]] if len(obs) >= 2 else obs
    )
    for row in target_obs:
        if row["observation_date"] not in analyzed_dates:
            process_sentinel_scene(row["observation_date"])

    # Ensure default change detection (e.g. 2023 vs latest 2026) and vulnerability analysis exist
    if not get_latest_change_detection() and len(obs) >= 2:
        # Prefer 2023 baseline vs latest observation (matching workflow)
        before_row = next((r for r in obs if r["year"] == 2023), obs[0])
        after_row = obs[-1]
        if before_row["observation_date"] != after_row["observation_date"]:
            run_change_detection(before_row["observation_date"], after_row["observation_date"])

    if not get_latest_vulnerability() and len(obs) >= 2:
        before_row = next((r for r in obs if r["year"] == 2023), obs[0])
        after_row = obs[-1]
        compute_vulnerability_analysis(before_row["observation_date"], after_row["observation_date"])
