"""Verification workflow helpers saving alert statuses, notes, and audit logs."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.alert_manager import get_alert_by_id, get_alert_counts
from database import execute_write, fetch_all


def update_alert_status(
    alert_id: int,
    new_status: str,
    reviewer: str = "Coastal Analyst",
    comment: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update an alert verification status (Verified/Rejected/Pending) and log audit entry."""
    valid_statuses = {"verified": "Verified", "rejected": "Rejected", "pending": "Pending"}
    normalized = valid_statuses.get(new_status.strip().lower())
    if not normalized:
        raise ValueError("Invalid verification status. Use Verified, Rejected, or Pending.")

    existing = get_alert_by_id(alert_id)
    if not existing:
        return None

    now_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    reviewer_clean = (reviewer or "Coastal Analyst").strip()[:80]
    note_value = existing.get("notes") if comment is None else comment.strip()[:1000]

    execute_write(
        """
        UPDATE alerts
        SET status = ?, reviewed_by = ?, reviewed_date = ?, notes = ?
        WHERE id = ?
        """,
        (normalized, reviewer_clean, now_date, note_value, alert_id),
    )

    execute_write(
        """
        INSERT INTO verification_logs (alert_id, action, status, reviewer, comment, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            alert_id,
            normalized.lower(),
            normalized,
            reviewer_clean,
            note_value or f"Alert marked as {normalized}.",
            now_iso,
        ),
    )

    return get_alert_by_id(alert_id)


def save_alert_note(
    alert_id: int,
    note_text: str,
    reviewer: str = "Coastal Analyst",
) -> Optional[Dict[str, Any]]:
    """Save reviewer comments for an alert in SQLite without changing its status."""
    existing = get_alert_by_id(alert_id)
    if not existing:
        return None

    cleaned = (note_text or "").strip()[:1000]
    reviewer_clean = (reviewer or "Coastal Analyst").strip()[:80]
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    execute_write(
        "UPDATE alerts SET notes = ? WHERE id = ?",
        (cleaned, alert_id),
    )

    execute_write(
        """
        INSERT INTO verification_logs (alert_id, action, status, reviewer, comment, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (alert_id, "note_saved", existing["status"], reviewer_clean, cleaned, now_iso),
    )

    return get_alert_by_id(alert_id)


def verify_all_pending(reviewer: str = "Coastal Analyst") -> Dict[str, Any]:
    """Batch-verify all currently pending alerts and record verification log entries."""
    pending = fetch_all("SELECT id FROM alerts WHERE LOWER(status) = 'pending'")
    updated_ids: List[int] = []
    for row in pending:
        res = update_alert_status(
            int(row["id"]),
            "Verified",
            reviewer=reviewer,
            comment=None,
        )
        if res:
            updated_ids.append(int(row["id"]))

    return {
        "updated_count": len(updated_ids),
        "updated_ids": updated_ids,
        "counts": get_alert_counts(),
    }
