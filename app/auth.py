from functools import wraps

from flask import abort, current_app, request
from flask_login import current_user

from app.extensions import login_manager
from app.models import User
from app.security import audit


def init_auth(_app):
    @login_manager.user_loader
    def load_user(user_id):
        if not str(user_id).isdigit():
            return None
        return db_get_user(int(user_id))


def db_get_user(user_id):
    from app.extensions import db

    return db.session.get(User, user_id)


def roles_required(*roles):
    """Wajibkan login, lalu tolak role yang tidak berhak di sisi server."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return current_app.login_manager.unauthorized()
            if current_user.role not in roles:
                audit("access_denied", f"Akses ditolak pada {request.path}")
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator
