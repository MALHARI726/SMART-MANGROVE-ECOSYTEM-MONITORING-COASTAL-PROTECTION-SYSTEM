import logging
from flask import Flask
from config import Config
from database.db import init_db
from routes import (
    alert_bp,
    change_detection_bp,
    dashboard_bp,
    verification_bp,
    vulnerability_bp,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def create_app() -> Flask:
    Config.ensure_directories()
    init_db()

    app = Flask(__name__)
    app.config.from_object(Config)

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(change_detection_bp)
    app.register_blueprint(vulnerability_bp)
    app.register_blueprint(alert_bp)
    app.register_blueprint(verification_bp)

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="127.0.0.1", port=5000, debug=True)
