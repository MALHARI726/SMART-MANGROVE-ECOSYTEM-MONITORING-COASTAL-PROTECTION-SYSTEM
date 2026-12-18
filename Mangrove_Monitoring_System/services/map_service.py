import json
import sqlite3
from typing import Any, Dict, List


def get_study_areas_list(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM study_areas ORDER BY CASE WHEN id = 'thane-creek' THEN 0 ELSE 1 END, name ASC"
    ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "region": r["region"],
            "country": r["country"],
            "centerLat": r["center_lat"],
            "centerLng": r["center_lng"],
            "zoom": r["zoom"],
            "bbox": json.loads(r["bbox_json"]),
            "baselineAreaHa": r["baseline_area_ha"],
            "boundaryGeoJson": json.loads(r["boundary_geojson"]),
            "mangroveBaselineGeoJson": json.loads(r["mangrove_baseline_geojson"]),
        }
        for r in rows
    ]
