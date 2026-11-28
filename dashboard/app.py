"""Flask application factory for the Mac Web Tracker dashboard."""

from __future__ import annotations

from pathlib import Path

from flask import Flask

from core.config import AppConfig
from core.csv_exporter import CsvExporter
from core.device_manager import DeviceManager
from core.statistics import Statistics
from core.storage import Storage
from dashboard.auth import get_or_create_secret_key
from dashboard.routes import build_routes


def create_app(app_config: AppConfig, storage: Storage | None = None) -> Flask:
    """Build the Flask app bound to a single local SQLite-backed storage."""
    app = Flask(__name__)
    storage = storage or Storage(Path(app_config.database))
    app.config["SECRET_KEY"] = get_or_create_secret_key(storage)

    app.config["MWT_STORAGE"] = storage
    app.config["MWT_DEVICE_MANAGER"] = DeviceManager(storage)
    app.config["MWT_STATISTICS"] = Statistics(storage)
    app.config["MWT_CSV_EXPORTER"] = CsvExporter(storage, app_config.csv_directory)

    app.register_blueprint(build_routes())
    return app
