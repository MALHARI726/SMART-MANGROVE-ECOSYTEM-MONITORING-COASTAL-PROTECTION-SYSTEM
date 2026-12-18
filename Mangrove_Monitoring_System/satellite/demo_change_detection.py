from typing import Any, Dict

ANALYSIS_PERIOD_WINDOWS = {
    "dry_winter": ("01-01", "02-28", "Dry Winter (Jan – Feb)"),
    "pre_monsoon": ("03-01", "05-15", "Pre-Monsoon (Mar – Mid May)"),
    "post_monsoon": ("11-01", "12-31", "Post-Monsoon (Nov – Dec)"),
    "dry_season": ("01-01", "05-15", "Dry Season Composite (Jan – Mid May)"),
}

_PERIOD_FACTORS = {
    "dry_winter": {"ndvi_offset": 0.02, "ndwi_offset": -0.02, "loss_mult": 1.0},
    "pre_monsoon": {"ndvi_offset": -0.03, "ndwi_offset": -0.05, "loss_mult": 1.15},
    "post_monsoon": {"ndvi_offset": 0.06, "ndwi_offset": 0.04, "loss_mult": 0.88},
    "dry_season": {"ndvi_offset": 0.0, "ndwi_offset": -0.03, "loss_mult": 1.05},
}


def generate_demo_change_detection_run(
    previous_year: int,
    current_year: int,
    period_key: str,
) -> Dict[str, Any]:
    """Generates consistent, deterministic Thane Creek demo Change Detection results
    without calling external Copernicus APIs.
    """
    win = ANALYSIS_PERIOD_WINDOWS.get(period_key, ANALYSIS_PERIOD_WINDOWS["dry_winter"])
    factor = _PERIOD_FACTORS.get(period_key, _PERIOD_FACTORS["dry_winter"])
    year_gap = max(1, current_year - previous_year)

    prev_ndvi_mean = round(0.63 + factor["ndvi_offset"] - (previous_year - 2020) * 0.004, 4)
    loss_drop = round(0.028 * year_gap * factor["loss_mult"] * 0.55, 4)
    curr_ndvi_mean = round(prev_ndvi_mean - min(0.11, loss_drop), 4)
    ndvi_diff = round(curr_ndvi_mean - prev_ndvi_mean, 4)

    prev_ndwi_mean = round(-0.14 + factor["ndwi_offset"], 4)
    curr_ndwi_mean = round(prev_ndwi_mean + 0.032 * min(3, year_gap), 4)
    ndwi_diff = round(curr_ndwi_mean - prev_ndwi_mean, 4)

    prev_nbr_mean = round(0.49 + factor["ndvi_offset"] * 0.6, 4)
    curr_nbr_mean = round(prev_nbr_mean - min(0.09, loss_drop * 0.85), 4)
    nbr_diff = round(curr_nbr_mean - prev_nbr_mean, 4)

    total_study_area_ha = 12450.0
    analysed_area_ha = 11920.0
    potential_loss_ha = round(185.0 * year_gap * factor["loss_mult"], 1)
    potential_gain_ha = round(55.0 * year_gap * (1.2 - factor["loss_mult"] * 0.2), 1)
    investigation_ha = round(82.0 + year_gap * 16.0 * factor["loss_mult"], 1)
    water_ha = 2840.0
    healthy_vegetation_ha = round(
        max(5200.0, analysed_area_ha - potential_loss_ha - investigation_ha - water_ha),
        1,
    )

    area_lost_km2 = round(potential_loss_ha / 100.0, 1)
    area_gained_km2 = round(potential_gain_ha / 100.0, 1)
    start_baseline_km2 = round(88.2 + max(0, 2023 - previous_year) * 0.9, 1)
    net_delta_km2 = round(area_gained_km2 - area_lost_km2, 1)
    area_change_pct = round((net_delta_km2 / start_baseline_km2) * 100.0, 1)

    trend_series = []
    for yr in range(previous_year, current_year + 1):
        t = (yr - previous_year) / year_gap if year_gap > 0 else 1.0
        trend_series.append({"year": yr, "areaKm2": round(start_baseline_km2 + net_delta_km2 * t, 1)})

    scale_loss = round(potential_loss_ha / 320.0, 2)
    scale_gain = round(potential_gain_ha / 210.0, 2)

    loss_polygons = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "classification": "Potential Vegetation Loss",
                    "sector": "Sector 7 · Airoli East Fringe",
                    "latitude": 19.157,
                    "longitude": 72.978,
                    "area_ha": round(145.0 * scale_loss, 1),
                    "ndvi_diff": -0.22,
                    "inside_mangrove_reference": True,
                    "reason": "Demo sample: Tidal bank retreat & eastern perimeter clearing signature (NDVI -0.22, NDWI +0.11).",
                    "verification_status": "Requires Human Verification",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[72.971, 19.164], [72.984, 19.164], [72.984, 19.151], [72.971, 19.151], [72.971, 19.164]]],
                },
            },
            {
                "type": "Feature",
                "properties": {
                    "classification": "Potential Vegetation Loss",
                    "sector": "Sector 8 · Vashi - Trombay Bank",
                    "latitude": 19.057,
                    "longitude": 72.985,
                    "area_ha": round(112.0 * scale_loss, 1),
                    "ndvi_diff": -0.18,
                    "inside_mangrove_reference": True,
                    "reason": "Demo sample: Southern mudflat shoreline erosion & canopy thinning (NDVI -0.18, NBR -0.14).",
                    "verification_status": "Requires Human Verification",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[72.976, 19.064], [72.993, 19.064], [72.993, 19.049], [72.976, 19.049], [72.976, 19.064]]],
                },
            },
            {
                "type": "Feature",
                "properties": {
                    "classification": "Potential Vegetation Loss",
                    "sector": "Sector 5 · Kanjurmarg Edge",
                    "latitude": 19.111,
                    "longitude": 72.953,
                    "area_ha": round(63.0 * scale_loss, 1),
                    "ndvi_diff": -0.15,
                    "inside_mangrove_reference": True,
                    "reason": "Demo sample: Perimeter drainage stress & localized canopy loss (NDVI -0.15).",
                    "verification_status": "Requires Human Verification",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[72.946, 19.118], [72.959, 19.118], [72.959, 19.104], [72.946, 19.104], [72.946, 19.118]]],
                },
            },
        ],
    }

    gain_polygons = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "classification": "Potential Vegetation Gain",
                    "sector": "Sector 1 · Central Sanctuary Core",
                    "area_ha": round(132.0 * scale_gain, 1),
                    "ndvi_diff": 0.16,
                    "reason": "Demo sample: Natural mangrove regeneration & mudflat colonization inside protected core.",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[72.951, 19.181], [72.968, 19.181], [72.968, 19.168], [72.951, 19.168], [72.951, 19.181]]],
                },
            },
            {
                "type": "Feature",
                "properties": {
                    "classification": "Potential Vegetation Gain",
                    "sector": "Sector 2 · Bhandup Inner Channel",
                    "area_ha": round(78.0 * scale_gain, 1),
                    "ndvi_diff": 0.13,
                    "reason": "Demo sample: Dense Avicennia canopy recovery along sheltered inner tidal creek.",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[72.947, 19.158], [72.960, 19.158], [72.960, 19.146], [72.947, 19.146], [72.947, 19.158]]],
                },
            },
        ],
    }

    investigation_polygons = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "classification": "Requires Investigation",
                    "sector": "Sector 3 · Ghansoli Fringe",
                    "area_ha": investigation_ha,
                    "ndvi_diff": -0.09,
                    "reason": "Demo sample: Moderate NBR/NDVI dip near urban buffer — requires field patrol check.",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[72.993, 19.138], [73.007, 19.138], [73.007, 19.122], [72.993, 19.122], [72.993, 19.138]]],
                },
            }
        ],
    }

    qs = f"prev={previous_year}&curr={current_year}&period={period_key}"

    return {
        "satelliteSource": "Demo Sentinel-2 Sample Dataset (Thane Creek)",
        "previousYear": previous_year,
        "currentYear": current_year,
        "analysisPeriod": win[2],
        "periodLabel": win[2],
        "periodKey": period_key,
        "previousAcquisitionDate": f"{previous_year}-{win[0][:2]}-14",
        "currentAcquisitionDate": f"{current_year}-{win[1][:2]}-18",
        "previousCloudPct": 4.2,
        "currentCloudPct": 5.8,
        "totalStudyAreaHa": total_study_area_ha,
        "analysedAreaHa": analysed_area_ha,
        "potentialLossHa": potential_loss_ha,
        "potentialGainHa": potential_gain_ha,
        "investigationHa": investigation_ha,
        "healthyVegetationHa": healthy_vegetation_ha,
        "waterHa": water_ha,
        "areaChangePct": area_change_pct,
        "areaLostKm2": area_lost_km2,
        "areaGainedKm2": area_gained_km2,
        "trendSeries": trend_series,
        "insights": {
            "summary": f"Mangrove cover decreased by {abs(area_change_pct)}% between {previous_year} and {current_year}.",
            "lossLocation": "Major loss is observed in the northern Airoli & Vashi-Trombay coastal sectors.",
            "gainLocation": "A small gain is visible in the sheltered central sanctuary channel.",
            "recommendation": "Immediate monitoring is recommended to prevent further loss.",
        },
        "hasReferenceDataset": True,
        "classificationScope": (
            "Demo Mode: Pre-built Thane Creek sample Sentinel-2 change detection layers "
            "& spectral indices (no external Copernicus API calls)."
        ),
        "ndviStats": {
            "previous": {"mean": prev_ndvi_mean, "min": -0.42, "max": 0.86, "validPixels": 1192000},
            "current": {"mean": curr_ndvi_mean, "min": -0.46, "max": 0.84, "validPixels": 1192000},
            "difference": ndvi_diff,
        },
        "ndwiStats": {
            "previous": {"mean": prev_ndwi_mean, "min": -0.68, "max": 0.72, "validPixels": 1192000},
            "current": {"mean": curr_ndwi_mean, "min": -0.65, "max": 0.76, "validPixels": 1192000},
            "difference": ndwi_diff,
        },
        "nbrStats": {
            "previous": {"mean": prev_nbr_mean, "min": -0.52, "max": 0.79, "validPixels": 1192000},
            "current": {"mean": curr_nbr_mean, "min": -0.56, "max": 0.75, "validPixels": 1192000},
            "difference": nbr_diff,
        },
        "rasterPaths": {
            "prevRgbUrl": f"/api/change-detection/visual/prev_rgb.svg?{qs}",
            "currRgbUrl": f"/api/change-detection/visual/curr_rgb.svg?{qs}",
            "ndviOverlayUrl": f"/api/change-detection/visual/ndvi.svg?{qs}",
            "ndwiOverlayUrl": f"/api/change-detection/visual/ndwi.svg?{qs}",
            "nbrOverlayUrl": f"/api/change-detection/visual/nbr.svg?{qs}",
            "changeOverlayUrl": f"/api/change-detection/visual/change.svg?{qs}",
        },
        "bounds": [19.01, 72.92, 19.22, 73.05],
        "lossPolygons": loss_polygons,
        "gainPolygons": gain_polygons,
        "investigationPolygons": investigation_polygons,
        "processingStatus": "Completed",
        "sourceLabel": "Demo Data · Thane Creek Change Detection",
    }


def render_demo_visual_svg(variant: str, prev_year: int, curr_year: int, period_key: str) -> str:
    is_prev = variant == "prev_rgb.svg"
    is_curr = variant == "curr_rgb.svg"
    is_ndvi = variant == "ndvi.svg"
    is_ndwi = variant == "ndwi.svg"
    is_nbr = variant == "nbr.svg"

    if is_prev:
        label = f"Thane Creek Sample · {prev_year} Baseline"
    elif is_curr:
        label = f"Thane Creek Sample · {curr_year} Comparison"
    elif is_ndvi:
        label = f"NDVI Layer ({curr_year})"
    elif is_ndwi:
        label = f"NDWI Water Layer ({curr_year})"
    elif is_nbr:
        label = f"NBR Disturbance Layer ({curr_year})"
    else:
        label = f"Change Classification ({prev_year} → {curr_year})"

    bg = "#0c2d48" if is_ndwi else ("#0d2818" if is_ndvi else ("#1f1b24" if is_nbr else "#0f2922"))
    creek_fill = "#2563eb" if is_ndwi else "#1d4ed8"
    veg_color = "#22c55e" if is_ndvi else ("#34d399" if is_nbr else "#166534")
    show_loss = is_curr or variant == "change.svg" or is_nbr
    loss_color = "#92400e" if is_curr else "#dc2626"
    gain_opacity = "0.55" if is_prev else "0.92"

    loss_markup = ""
    if show_loss:
        loss_markup = f"""<!-- Potential loss & stress patches ({period_key}) -->
  <polygon points="245,170 286,172 284,230 242,226" fill="{loss_color}" opacity="0.88" />
  <polygon points="285,565 362,568 358,642 280,636" fill="{loss_color}" opacity="0.86" />
  <polygon points="140,370 198,372 196,428 136,424" fill="{loss_color}" opacity="0.78" />
  <polygon points="390,275 452,278 448,348 386,342" fill="#eab308" opacity="0.82" />"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 820" width="640" height="820">
  <rect width="640" height="820" fill="{bg}" />
  <path d="M 310 20 C 295 140, 260 220, 285 330 C 310 440, 275 560, 325 790 L 385 790 C 350 560, 365 440, 345 330 C 330 220, 355 140, 365 20 Z" fill="{creek_fill}" opacity="0.88" />
  <polygon points="150,150 275,140 288,265 235,310 142,270" fill="{veg_color}" opacity="0.85" />
  <polygon points="130,340 262,332 276,480 185,515 118,440" fill="{veg_color}" opacity="0.82" />
  <polygon points="365,245 480,240 495,410 390,455 352,360" fill="{veg_color}" opacity="0.80" />
  <polygon points="180,550 370,545 415,675 255,705 162,635" fill="{veg_color}" opacity="0.78" />
  <polygon points="175,172 242,168 245,222 178,225" fill="#16a34a" opacity="{gain_opacity}" />
  {loss_markup}
  <polygon points="95,40 535,40 570,380 515,765 130,775 75,400" fill="none" stroke="#e2e8f0" stroke-width="3" stroke-dasharray="10,8" opacity="0.7" />
  <rect x="18" y="18" width="430" height="38" rx="6" fill="#0f172a" opacity="0.82" />
  <text x="32" y="43" fill="#f8fafc" font-family="Inter, Arial, sans-serif" font-size="16" font-weight="600">{label}</text>
</svg>"""
