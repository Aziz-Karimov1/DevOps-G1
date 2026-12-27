import importlib
import os
import pkgutil
import secrets
import sqlite3

from flask import Flask, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        DATABASE=os.environ.get("DATABASE_PATH", os.path.join(app.instance_path, "sms.sqlite")),
        APP_VERSION=os.environ.get("APP_VERSION", "local"),
        PASSWORD_HASH_METHOD="scrypt",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",  # other sites can't submit forms using a signed-in session
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    app.config.setdefault("SEED_ACTIVITY", not app.config["TESTING"])
    os.makedirs(app.instance_path, exist_ok=True)
    app.config["SECRET_KEY"] = app.config["SECRET_KEY"] or load_secret_key(app.instance_path)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)  # Beanstalk's nginx passes on the visitor's address

    from . import auth, dashboard, db, demo
    from .barcode import code39_svg
    db.init_app(app)
    with app.app_context():
        app.config["DUMMY_HASH"] = auth.hash_password(secrets.token_hex(8))
        demo.seed(app.config["SEED_ACTIVITY"])

    app.register_blueprint(auth.bp)
    nav = register_features(app)
    app.before_request(auth.check_access)
    app.jinja_env.globals["barcode"] = code39_svg

    @app.context_processor
    def inject_shared():
        user = g.get("user")
        return {"nav_items": [i for i in nav if auth.can_open(user, i["endpoint"])] if user else [],
                "can_open": lambda endpoint: auth.can_open(user, endpoint),
                "user": user, "app_version": app.config["APP_VERSION"]}

    @app.after_request
    def security_headers(response):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "form-action 'self'; base-uri 'self'; frame-ancestors 'none'")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if request.endpoint != "static":
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.errorhandler(HTTPException)
    def error_page(error):
        return render_template("error.html", error=error), error.code

    @app.route("/")
    def index():
        if g.user["role"] == "student":
            return render_template("dashboard/student.html", d=dashboard.student_summary(g.user["student_id"]))
        return render_template("dashboard/staff.html", d=dashboard.staff_overview())

    @app.route("/health")
    def health():
        try:
            db.get_db().execute("SELECT 1")
        except sqlite3.Error:
            return jsonify(status="db_error"), 500
        return jsonify(status="ok", version=app.config["APP_VERSION"])

    return app


def load_secret_key(folder):
    """Use SECRET_KEY from the environment. Without one, create a random key that all workers share."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(folder, "secret_key")
    if not os.path.exists(path):
        draft = f"{path}.{os.getpid()}"
        with open(draft, "w", encoding="ascii") as handle:
            handle.write(secrets.token_hex(32))
        try:
            os.link(draft, path)  # fails if another worker got there first, so its key is kept
        except FileExistsError:
            pass
        finally:
            os.remove(draft)
    with open(path, encoding="ascii") as handle:
        return handle.read()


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
            "blueprint": bp.name,
            "owner": getattr(module, "OWNER", ""),
            "order": getattr(module, "NAV_ORDER", 99),
        })
    nav.sort(key=lambda item: item["order"])
    return nav
