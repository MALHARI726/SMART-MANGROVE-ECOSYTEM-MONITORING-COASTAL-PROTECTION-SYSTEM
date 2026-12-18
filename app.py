import os
import sys
from pathlib import Path

# Ensure smart_mangrove_monitoring package root is on sys.path whether run from root or subfolder
APP_ROOT = Path(__file__).resolve().parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from flask import Flask, jsonify

from config import Config
from routes import api_bp, pages_bp
from services.bootstrap import ensure_initialized
from utils.logger import setup_logger


def create_app() -> Flask:
    app = Flask(
        __name__,
        template_folder=str(APP_ROOT / "templates"),
        static_folder=str(APP_ROOT / "static"),
    )
    app.config.from_object(Config)
    logger = setup_logger(log_dir=APP_ROOT / "data")

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp)

    @app.errorhandler(404)
    def handle_404(err):
        return jsonify({"error": "Resource not found."}), 404

    @app.errorhandler(500)
    def handle_500(err):
        logger.exception("Unhandled server error: %s", err)
        return jsonify({"error": "Internal server error."}), 500

    with app.app_context():
        ensure_initialized(process_all_years=False)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG)
