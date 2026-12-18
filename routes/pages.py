from datetime import datetime, timezone
from flask import Blueprint, render_template

from config import Config

pages_bp = Blueprint("pages", __name__)


def _common_ctx(active_page: str) -> dict:
    return {
        "app_name": Config.APP_NAME,
        "app_subtitle": Config.APP_SUBTITLE,
        "active_page": active_page,
        "display_date": datetime.now(timezone.utc).strftime("%b %d, %Y"),
        "map_center_lat": Config.MAP_CENTER[0],
        "map_center_lon": Config.MAP_CENTER[1],
        "map_zoom": Config.MAP_ZOOM,
    }


@pages_bp.route("/")
def dashboard():
    return render_template("dashboard.html", **_common_ctx("dashboard"))


@pages_bp.route("/change-detection")
def change_detection():
    return render_template("change_detection.html", **_common_ctx("change_detection"))


@pages_bp.route("/vulnerability")
def vulnerability():
    return render_template("vulnerability.html", **_common_ctx("vulnerability"))


@pages_bp.route("/alerts")
def alerts():
    return render_template("alerts.html", **_common_ctx("alerts"))
