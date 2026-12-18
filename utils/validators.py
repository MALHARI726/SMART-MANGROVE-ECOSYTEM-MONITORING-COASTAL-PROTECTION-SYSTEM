VALID_VERIFICATION_STATUSES = {"Pending", "Under Review", "Verified", "Rejected", "Resolved"}


def validate_observation_pair(earlier_id: str | None, later_id: str | None) -> tuple[bool, str]:
    if not earlier_id or not later_id:
        return False, "Both earlier and later Sentinel-2 observation IDs are required."
    if earlier_id == later_id:
        return False, "Select two distinct observation dates for change detection."
    return True, ""


def validate_verification_status(status: str | None) -> tuple[bool, str]:
    if not status or status not in VALID_VERIFICATION_STATUSES:
        return False, f"Status must be one of: {', '.join(sorted(VALID_VERIFICATION_STATUSES))}."
    return True, ""
