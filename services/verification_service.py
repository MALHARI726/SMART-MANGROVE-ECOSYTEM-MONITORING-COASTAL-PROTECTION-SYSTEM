from datetime import datetime, timezone
from database.db import get_connection


def update_verification(alert_id: int, status: str, notes: str = "", analyst_name: str = "Analyst") -> dict:
    conn = get_connection()
    try:
        row = conn.execute("SELECT id FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        if not row:
            raise ValueError(f"Alert {alert_id} not found.")
        now = datetime.now(timezone.utc).isoformat()
        conn.execute("UPDATE alerts SET status = ? WHERE id = ?", (status, alert_id))
        conn.execute(
            """
            INSERT INTO verification (alert_id, verification_status, notes, analyst_name, verified_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (alert_id, status, notes, analyst_name, now),
        )
        conn.commit()
        return {
            "alert_id": alert_id,
            "status": status,
            "notes": notes,
            "analyst_name": analyst_name,
            "verified_at": now,
        }
    finally:
        conn.close()
