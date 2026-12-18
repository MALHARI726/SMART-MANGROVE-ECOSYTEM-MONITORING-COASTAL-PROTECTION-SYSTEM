import sqlite3
from datetime import datetime, timezone
from typing import Tuple

ALLOWED_REVIEW_STATUSES = {"Verified", "Rejected", "Needs Inspection"}


def record_alert_review(
    conn: sqlite3.Connection,
    alert_id: int,
    data_mode: str,
    new_status: str,
    reviewer_name: str,
    comment: str,
) -> Tuple[bool, str]:
    if new_status not in ALLOWED_REVIEW_STATUSES:
        return False, "Review status must be Verified, Rejected, or Needs Inspection."
    if not reviewer_name.strip() or not comment.strip():
        return False, "Reviewer name and comment are required."

    row = conn.execute(
        "SELECT * FROM alerts WHERE id = ? AND data_mode = ?", (alert_id, data_mode)
    ).fetchone()
    if not row:
        return False, "Alert not found in the active data mode."

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        conn.execute("BEGIN;")
        conn.execute(
            "UPDATE alerts SET review_status = ?, updated_at = ? WHERE id = ? AND data_mode = ?",
            (new_status, now, alert_id, data_mode),
        )
        conn.execute(
            """
            INSERT INTO expert_reviews (
                alert_id, data_mode, reviewer_name, previous_status, new_status, comment, reviewed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (alert_id, data_mode, reviewer_name.strip(), row["review_status"], new_status, comment.strip(), now),
        )
        conn.commit()
        return True, f"Alert {row['alert_code']} marked as {new_status}."
    except Exception as exc:
        conn.rollback()
        return False, str(exc)
