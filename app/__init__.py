import importlib
import os
import pkgutil
import sqlite3

from flask import Flask, jsonify, render_template


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
        DATABASE=os.environ.get("DATABASE_PATH", os.path.join(app.instance_path, "sms.sqlite")),
        APP_VERSION=os.environ.get("APP_VERSION", "local"),
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)

    from . import db
    db.init_app(app)

    nav = register_features(app)

    @app.context_processor
    def inject_nav():
        return {"nav_items": nav, "nav_endpoints": {item["endpoint"] for item in nav},
                "app_version": app.config["APP_VERSION"]}

    @app.route("/")
    def index():
        return render_template("index.html", features=nav)

    @app.route("/health")
    def health():
        try:
            db.get_db().execute("SELECT 1")
        except sqlite3.Error:
            return jsonify(status="db_error"), 500
        return jsonify(status="ok", version=app.config["APP_VERSION"])

    return app


def register_features(app):
    """Register every module in app/features that exposes a Flask blueprint called `bp`.

    Each team member adds one module here, so adding a feature never requires editing a shared file.
    """
    from . import features

    nav = []
    for info in sorted(pkgutil.iter_modules(features.__path__), key=lambda m: m.name):
        module = importlib.import_module(f"{features.__name__}.{info.name}")
        bp = getattr(module, "bp", None)
        if bp is None:
            continue
        app.register_blueprint(bp)
        nav.append({
            "label": getattr(module, "NAV_LABEL", bp.name.title()),
            "endpoint": getattr(module, "NAV_ENDPOINT", f"{bp.name}.index"),
            "owner": getattr(module, "OWNER", ""),
            "summary": getattr(module, "SUMMARY", ""),
            "order": getattr(module, "NAV_ORDER", 99),
        })
    nav.sort(key=lambda item: item["order"])
    return nav
