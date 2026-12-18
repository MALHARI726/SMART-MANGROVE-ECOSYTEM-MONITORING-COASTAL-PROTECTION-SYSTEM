"""Alert management helpers for querying and filtering Thane Creek alerts."""

from typing import Any, Dict, List, Optional

from database import fetch_all, fetch_one


def list_alerts(
    status: Optional[str] = None,
    severity: Optional[str] = None,
    sector: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return environmental alerts filtered by status, severity, or sector."""
    clauses: List[str] = []
    params: List[Any] = []

    if status and status.lower() != "all":
        clauses.append("LOWER(status) = ?")
        params.append(status.lower())
    if severity and severity.lower() != "all":
        clauses.append("LOWER(severity) = ?")
        params.append(severity.lower())
    if sector and sector.lower() != "all":
        clauses.append("LOWER(sector) = ?")
        params.append(sector.lower())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = (
        f"SELECT * FROM alerts {where_sql} "
        "ORDER BY CASE LOWER(severity) "
        "WHEN 'high' THEN 1 WHEN 'medium' THEN 2 WHEN 'low' THEN 3 ELSE 4 END, "
        "detected_date DESC, id ASC"
    )
    return fetch_all(query, tuple(params))


def get_alert_by_id(alert_id: int) -> Optional[Dict[str, Any]]:
    """Retrieve one alert along with its verification history."""
    alert = fetch_one("SELECT * FROM alerts WHERE id = ?", (alert_id,))
    if not alert:
        return None
    logs = fetch_all(
        "SELECT id, action, status, reviewer, comment, created_at "
        "FROM verification_logs WHERE alert_id = ? ORDER BY id DESC",
        (alert_id,),
    )
    alert["history"] = logs
    return alert


def get_alert_counts() -> Dict[str, int]:
    """Return summary counts of pending, verified, rejected, and total alerts."""
    rows = fetch_all("SELECT status, COUNT(*) as count FROM alerts GROUP BY status")
    counts = {"total": 0, "pending": 0, "verified": 0, "rejected": 0}
    for row in rows:
        key = row["status"].lower()
        cnt = int(row["count"])
        counts["total"] += cnt
        if key in counts:
            counts[key] = cnt
    return counts
