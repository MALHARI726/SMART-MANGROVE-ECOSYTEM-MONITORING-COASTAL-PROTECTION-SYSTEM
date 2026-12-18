import re
import uuid
from pathlib import Path
from typing import Optional, Tuple

ALLOWED_ISSUE_TYPES = {
    "Possible mangrove loss",
    "Pollution observation",
    "Coastal damage",
    "Illegal dumping",
    "Other",
}

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
SAFE_FILENAME_RE = re.compile(r"^[a-f0-9-]+\.(jpg|jpeg|png)$", re.IGNORECASE)
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def validate_field_report_input(
    location: str,
    latitude: float,
    longitude: float,
    issue_type: str,
    description: str,
) -> Tuple[bool, str]:
    if not location or len(location.strip()) < 3:
        return False, "Location description must be at least 3 characters."
    if not (-90.0 <= latitude <= 90.0):
        return False, "Latitude must be between -90 and 90."
    if not (-180.0 <= longitude <= 180.0):
        return False, "Longitude must be between -180 and 180."
    if issue_type not in ALLOWED_ISSUE_TYPES:
        return False, "Invalid issue type selected."
    if not description or len(description.strip()) < 10:
        return False, "Description must be at least 10 characters."
    return True, ""


def save_validated_upload(
    file_bytes: bytes,
    original_filename: str,
    content_type: str,
    upload_dir: Path,
) -> Tuple[bool, Optional[str], str]:
    ext = Path(original_filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False, None, "Only JPG, JPEG, and PNG image files are allowed."
    if content_type not in ("image/jpeg", "image/png"):
        return False, None, "Invalid image MIME type."
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        return False, None, "Uploaded photograph exceeds 5 MB maximum size."

    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}{ext}"
    resolved_dir = upload_dir.resolve()
    dest = (resolved_dir / safe_name).resolve()

    if not str(dest).startswith(str(resolved_dir) + "/") and not str(dest).startswith(str(resolved_dir) + "\\"):
        return False, None, "Invalid upload path."

    dest.write_bytes(file_bytes)
    return True, safe_name, ""


def resolve_safe_upload_path(filename: str, upload_dir: Path) -> Optional[Path]:
    if not SAFE_FILENAME_RE.match(filename):
        return None
    resolved_dir = upload_dir.resolve()
    target = (resolved_dir / filename).resolve()
    if not str(target).startswith(str(resolved_dir) + "/") and not str(target).startswith(str(resolved_dir) + "\\"):
        return None
    if not target.exists():
        return None
    return target
