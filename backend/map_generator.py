"""Map data generator producing real Thane Creek border geometries and GeoJSON layers."""

from typing import Any, Dict, List, Tuple

from config import Config
from database import fetch_all

# Exact West Bank shoreline vertices from OpenStreetMap Thane Creek Flamingo Sanctuary
WEST_BANK_BORDER: List[Tuple[float, float]] = [
    (19.054322, 72.943381),
    (19.059279, 72.942503),
    (19.059928, 72.945313),
    (19.061023, 72.946858),
    (19.064349, 72.949541),
    (19.067999, 72.953382),
    (19.071731, 72.952866),
    (19.074164, 72.952330),
    (19.076294, 72.950528),
    (19.078220, 72.950442),
    (19.081039, 72.949884),
    (19.083006, 72.949176),
    (19.087062, 72.949820),
    (19.089982, 72.949304),
    (19.096247, 72.948425),
    (19.105980, 72.952759),
    (19.111130, 72.945700),
    (19.114496, 72.943940),
    (19.111759, 72.946601),
    (19.110765, 72.949412),
    (19.110481, 72.951622),
    (19.120389, 72.957117),
    (19.125795, 72.960707),
    (19.128667, 72.961428),
    (19.132438, 72.959175),
    (19.135176, 72.962378),
    (19.138823, 72.966728),
    (19.140040, 72.968638),
    (19.146466, 72.972414),
    (19.146648, 72.973723),
    (19.149587, 72.974989),
    (19.152932, 72.976255),
    (19.155972, 72.976685),
    (19.160682, 72.976090),
    (19.169892, 72.976972),
    (19.175214, 72.978663),
    (19.183500, 72.980200),
    (19.189940, 72.981000),
]

# East Bank shoreline (Navi Mumbai side: Vitawa -> Airoli -> Rabale -> Ghansoli -> Kopar Khairane -> Vashi -> Nerul)
EAST_BANK_BORDER: List[Tuple[float, float]] = [
    (19.189940, 72.988500),
    (19.183435, 72.988800),
    (19.174880, 72.989600),
    (19.169500, 72.989900),
    (19.160380, 72.989910),
    (19.154500, 72.989100),
    (19.147100, 72.987870),
    (19.139800, 72.988500),
    (19.131500, 72.989800),
    (19.119100, 72.990500),
    (19.108800, 72.991200),
    (19.098500, 72.990800),
    (19.088000, 72.989600),
    (19.080640, 72.988200),
    (19.075590, 72.984170),
    (19.069500, 72.985500),
    (19.063410, 72.986200),
    (19.057530, 72.989500),
    (19.052500, 72.992500),
]

# Exact OSM Thane Creek Flamingo Sanctuary polygon (west bank & mid-channel line)
FLAMINGO_SANCTUARY_BORDER: List[List[float]] = [
    [19.059279, 72.942503],
    [19.054322, 72.943381],
    [19.057441, 72.952591],
    [19.058629, 72.952330],
    [19.066133, 72.954862],
    [19.066499, 72.956493],
    [19.066357, 72.958059],
    [19.067837, 72.967586],
    [19.096836, 72.968101],
    [19.146709, 72.980633],
    [19.159617, 72.981455],
    [19.173802, 72.983268],
    [19.175214, 72.978663],
    [19.169892, 72.976972],
    [19.160682, 72.976090],
    [19.155972, 72.976685],
    [19.152932, 72.976255],
    [19.149587, 72.974989],
    [19.146648, 72.973723],
    [19.146466, 72.972414],
    [19.140040, 72.968638],
    [19.138823, 72.966728],
    [19.135176, 72.962378],
    [19.132438, 72.959175],
    [19.128667, 72.961428],
    [19.127530, 72.961061],
    [19.125795, 72.960707],
    [19.120389, 72.957117],
    [19.110481, 72.951622],
    [19.110765, 72.949412],
    [19.111759, 72.946601],
    [19.114597, 72.944391],
    [19.114496, 72.943940],
    [19.111130, 72.945700],
    [19.105980, 72.952759],
    [19.096247, 72.948425],
    [19.089982, 72.949304],
    [19.087062, 72.949820],
    [19.083006, 72.949176],
    [19.081039, 72.949884],
    [19.078220, 72.950442],
    [19.076294, 72.950528],
    [19.074164, 72.952330],
    [19.071731, 72.952866],
    [19.067999, 72.953382],
    [19.067310, 72.953360],
    [19.064349, 72.949541],
    [19.061023, 72.946858],
    [19.059928, 72.945313],
    [19.059339, 72.943940],
    [19.059279, 72.942503],
]


def interpolate_shore_lng(lat: float, side: str) -> float:
    """Linearly interpolate the west or east Thane Creek shoreline longitude at a given latitude."""
    pts = sorted(WEST_BANK_BORDER if side == "west" else EAST_BANK_BORDER, key=lambda p: p[0])
    if lat <= pts[0][0]:
        return pts[0][1]
    if lat >= pts[-1][0]:
        return pts[-1][1]
    for i in range(len(pts) - 1):
        lat1, lng1 = pts[i]
        lat2, lng2 = pts[i + 1]
        if lat1 <= lat <= lat2:
            if lat2 == lat1:
                return lng1
            ratio = (lat - lat1) / (lat2 - lat1)
            return lng1 + ratio * (lng2 - lng1)
    return pts[-1][1]


def get_sanctuary_boundaries() -> List[Dict[str, Any]]:
    """Return accurate dashed boundary polygons following the real Thane Creek shoreline."""
    creek_border = (
        [[lat, lng] for lat, lng in WEST_BANK_BORDER]
        + [[lat, lng] for lat, lng in EAST_BANK_BORDER]
        + [[19.049500, 72.976500], [WEST_BANK_BORDER[0][0], WEST_BANK_BORDER[0][1]]]
    )

    return [
        {
            "name": "Thane Creek Border",
            "coordinates": creek_border,
            "style": "primary",
        },
        {
            "name": "Thane Creek Flamingo Sanctuary (West Bank)",
            "coordinates": FLAMINGO_SANCTUARY_BORDER,
            "style": "secondary",
        },
    ]


def get_map_payload(mode: str = "vulnerability") -> Dict[str, Any]:
    """Return monitoring cells, creek border boundaries, and alert pins for Leaflet maps."""
    cells = fetch_all("SELECT * FROM monitoring_cells ORDER BY lat DESC, lng ASC")
    alerts = fetch_all(
        "SELECT id, alert_code, title, severity, status, sector, location_detail, "
        "area_lost_km2, lat, lng, detected_date FROM alerts ORDER BY id ASC"
    )

    return {
        "site": Config.SITE_NAME,
        "center": [Config.SITE_CENTER_LAT, Config.SITE_CENTER_LNG],
        "zoom": Config.SITE_DEFAULT_ZOOM,
        "mode": mode,
        "cells": cells,
        "boundaries": get_sanctuary_boundaries(),
        "alerts": alerts,
    }


def get_alert_focus_cells(lat: float, lng: float, is_high_severity: bool = True) -> List[Dict[str, Any]]:
    """Return a clean local neighborhood grid of cells centered on an alert for before/after verification."""
    nearby = fetch_all(
        "SELECT * FROM monitoring_cells WHERE ABS(lat - ?) < 0.022 AND ABS(lng - ?) < 0.020",
        (lat, lng),
    )
    if len(nearby) >= 10:
        return nearby

    generated: List[Dict[str, Any]] = []
    for r in range(-3, 4):
        for c in range(-2, 3):
            clat = round(lat + r * 0.0040, 5)
            clng = round(lng + c * 0.0038, 5)
            is_loss = (is_high_severity and c >= 1 and abs(r) <= 2) or (not is_high_severity and c == 1 and r == 0)
            generated.append(
                {
                    "cell_id": f"LOC-{r+3}-{c+2}",
                    "lat": clat,
                    "lng": clng,
                    "change_status": "loss" if is_loss else "stable",
                    "risk_level": "high" if is_loss else "low",
                }
            )
    return generated
