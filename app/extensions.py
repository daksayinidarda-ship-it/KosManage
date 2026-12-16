from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from sqlalchemy import event
from sqlalchemy.engine import Engine

db = SQLAlchemy()
csrf = CSRFProtect()

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Silakan masuk terlebih dahulu."
login_manager.login_message_category = "warning"
login_manager.session_protection = "basic"


@event.listens_for(Engine, "connect")
def enforce_sqlite_foreign_keys(dbapi_connection, _connection_record):
    """Aktifkan foreign key SQLite pada setiap koneksi baru."""
    module_name = dbapi_connection.__class__.__module__
    if not module_name.startswith("sqlite3"):
        return
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
