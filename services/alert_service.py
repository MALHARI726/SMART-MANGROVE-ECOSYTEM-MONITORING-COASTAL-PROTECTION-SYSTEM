from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from database.db import db_session


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def list_alerts(filter_by: str = "all", limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Retrieve alerts from SQLite with optional status/severity filtering."""
    query = "SELECT * FROM alerts"
    params: List[Any] = []

    if filter_by in {"Pending", "Verified", "Rejected"}:
        query += " WHERE status = ?"
        params.append(filter_by)
    elif filter_by in {"High", "Medium", "Low"}:
        query += " WHERE severity = ?"
        params.append(filter_by)

    query += """
        ORDER BY
            CASE severity WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END ASC,
            area_change_km2 DESC,
            id DESC
    """
    if limit is not None:
        query += " LIMIT ?"
        params.append(int(limit))

    with db_session() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def get_alert_detail(alert_id: int) -> Optional[Dict[str, Any]]:
    """Get a single alert and its SQLite verification history."""
    with db_session() as conn:
        row = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        if not row:
            return None
        history = conn.execute(
            "SELECT * FROM verification_records WHERE alert_id = ? ORDER BY id DESC",
            (alert_id,),
        ).fetchall()
    result = dict(row)
    result["verification_history"] = [dict(h) for h in history]
    return result


def verify_alert(alert_id: int, new_status: str, notes: str = "") -> Optional[Dict[str, Any]]:
    """Persist analyst verification decision ('Verified' or 'Rejected') and audit record in SQLite."""
    now = _now_iso()
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        if not existing:
            return None

        prev_status = existing["status"]
        final_notes = notes.strip() if notes and notes.strip() else (existing["notes"] or "")

        conn.execute(
            "UPDATE alerts SET status = ?, notes = ?, updated_at = ? WHERE id = ?",
            (new_status, final_notes, now, alert_id),
        )
        conn.execute(
            """
            INSERT INTO verification_records (alert_id, previous_status, new_status, analyst_notes, verified_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (alert_id, prev_status, new_status, final_notes, now),
        )
        updated = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
    return dict(updated)


def update_alert_note(alert_id: int, notes: str) -> Optional[Dict[str, Any]]:
    """Update analyst notes on an alert without changing verification status."""
    now = _now_iso()
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        if not existing:
            return None
        conn.execute(
            "UPDATE alerts SET notes = ?, updated_at = ? WHERE id = ?",
            (notes.strip(), now, alert_id),
        )
        conn.execute(
            """
            INSERT INTO verification_records (alert_id, previous_status, new_status, analyst_notes, verified_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (alert_id, existing["status"], existing["status"], notes.strip(), now),
        )
        updated = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
    return dict(updated)


def verify_all_pending() -> int:
    """Bulk-verify all Pending alerts and record audit entries."""
    now = _now_iso()
    with db_session() as conn:
        pending = conn.execute("SELECT id, status, notes FROM alerts WHERE status = 'Pending'").fetchall()
        for row in pending:
            conn.execute(
                "UPDATE alerts SET status = 'Verified', updated_at = ? WHERE id = ?",
                (now, row["id"]),
            )
            conn.execute(
                """
                INSERT INTO verification_records (alert_id, previous_status, new_status, analyst_notes, verified_at)
                VALUES (?, ?, 'Verified', ?, ?)
                """,
                (row["id"], row["status"], row["notes"] or "Bulk verified by analyst.", now),
            )
    return len(pending)
