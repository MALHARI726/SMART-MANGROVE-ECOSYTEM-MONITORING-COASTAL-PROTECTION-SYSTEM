import re
from typing import Optional, Tuple

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VALID_VERIFICATION_ACTIONS = {"Verified", "Rejected"}
VALID_ALERT_FILTERS = {"all", "Pending", "Verified", "Rejected", "High", "Medium", "Low"}


def validate_date_str(value: str) -> Tuple[bool, Optional[str]]:
    """Validate YYYY-MM-DD date string."""
    if not isinstance(value, str) or not DATE_RE.match(value.strip()):
        return False, "Date must be in YYYY-MM-DD format."
    return True, None


def validate_verification_payload(data: dict) -> Tuple[bool, Optional[str]]:
    """Validate alert verification payload."""
    if not isinstance(data, dict):
        return False, "Invalid JSON payload."
    status = data.get("status")
    if status not in VALID_VERIFICATION_ACTIONS:
        return False, "Status must be 'Verified' or 'Rejected'."
    notes = data.get("notes", "")
    if not isinstance(notes, str) or len(notes) > 2000:
        return False, "Notes must be a string up to 2000 characters."
    return True, None


def validate_note_payload(data: dict) -> Tuple[bool, Optional[str]]:
    """Validate alert note update payload."""
    if not isinstance(data, dict):
        return False, "Invalid JSON payload."
    notes = data.get("notes")
    if not isinstance(notes, str) or not notes.strip():
        return False, "Notes cannot be empty."
    if len(notes) > 2000:
        return False, "Notes must be up to 2000 characters."
    return True, None
