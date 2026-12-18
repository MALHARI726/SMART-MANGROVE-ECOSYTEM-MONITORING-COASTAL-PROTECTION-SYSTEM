from .dashboard_routes import dashboard_bp
from .change_detection_routes import change_detection_bp
from .vulnerability_routes import vulnerability_bp
from .alert_routes import alert_bp
from .verification_routes import verification_bp

__all__ = [
    "dashboard_bp",
    "change_detection_bp",
    "vulnerability_bp",
    "alert_bp",
    "verification_bp",
]
