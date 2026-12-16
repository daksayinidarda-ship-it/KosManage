import os
from pathlib import Path

from flask import Flask
from sqlalchemy.pool import StaticPool

from app.auth import init_auth
from app.extensions import csrf, db, login_manager
from app.routes import register_routes
from app.security import configure_logging, register_security
from config import Config

LABELS = {
    "tersedia": "Tersedia",
    "terisi": "Terisi",
    "aktif": "Aktif",
    "nonaktif": "Nonaktif",
    "lunas": "Lunas",
    "belum_lunas": "Belum Lunas",
    "admin": "ADMIN",
    "user": "USER",
}


def create_app(config_class=Config):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)

    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "")
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY belum diatur. Salin .env.example menjadi .env lalu isi SECRET_KEY."
        )

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if database_url:
            app.config["SQLALCHEMY_DATABASE_URI"] = database_url
        else:
            os.makedirs(app.instance_path, exist_ok=True)
            db_path = Path(app.instance_path) / "kosmanage.db"
            app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + db_path.as_posix()

    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    engine_options = {"connect_args": {"check_same_thread": False}}
    if uri.startswith("sqlite") and ":memory:" in uri:
        engine_options["poolclass"] = StaticPool
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = engine_options
    app.config["DEBUG"] = False
    app.config["PROPAGATE_EXCEPTIONS"] = False

    os.makedirs(app.instance_path, exist_ok=True)
    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    configure_logging(app)
    register_security(app)
    init_auth(app)
    register_routes(app)
    _register_template_helpers(app)

    with app.app_context():
        db.create_all()
        if not app.config.get("TESTING"):
            from app.seed import seed_database

            seed_database()
    return app


def _register_template_helpers(app):
    @app.template_filter("rupiah")
    def rupiah(value):
        try:
            number = int(value)
        except (TypeError, ValueError):
            return "-"
        return "Rp " + f"{number:,}".replace(",", ".")

    @app.template_filter("tanggal")
    def tanggal(value):
        if not value:
            return "-"
        return value.strftime("%d-%m-%Y")

    @app.context_processor
    def inject_labels():
        return {"labels": LABELS}
