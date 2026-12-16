import logging
import os
from logging.handlers import RotatingFileHandler

from flask import current_app, has_request_context, render_template, request
from flask_login import current_user
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

ASSESSMENT_MATRIX = [
    {
        "no": "1",
        "asset": "Akun dan sesi pengguna",
        "threat": "Seseorang membuka aplikasi tanpa identitas",
        "vulnerability": "Tidak adanya authentication",
        "risk": "Tinggi",
        "control": "Login username dan password, hash Werkzeug, sesi Flask-Login, logout",
        "status": "Diterapkan",
    },
    {
        "no": "2",
        "asset": "Data kamar, penghuni, dan pembayaran",
        "threat": "Pengguna biasa mengubah atau menghapus data",
        "vulnerability": "Lemahnya authorization pada endpoint",
        "risk": "Tinggi",
        "control": "RBAC ADMIN dan USER dicek di backend pada setiap route",
        "status": "Diterapkan",
    },
    {
        "no": "3",
        "asset": "SECRET_KEY dan kata sandi akun demo",
        "threat": "Rahasia bocor lewat source code atau image",
        "vulnerability": "Password hard-code atau credential leakage",
        "risk": "Tinggi",
        "control": "Rahasia hanya dari environment. .env tidak masuk image maupun git",
        "status": "Diterapkan",
    },
    {
        "no": "4",
        "asset": "Container aplikasi",
        "threat": "Proses yang berhasil ditembus mendapat hak root",
        "vulnerability": "Container berjalan menggunakan root",
        "risk": "Tinggi",
        "control": "User appuser non-root, cap_drop ALL, no-new-privileges",
        "status": "Diterapkan",
    },
    {
        "no": "5",
        "asset": "Berkas database SQLite",
        "threat": "Database dibaca langsung dari jaringan",
        "vulnerability": "Database dapat diakses tanpa pembatasan",
        "risk": "Sedang",
        "control": "SQLite tidak membuka port. Berkas ada di volume dan hanya lewat aplikasi yang login",
        "status": "Diterapkan",
    },
    {
        "no": "6",
        "asset": "Form ubah data",
        "threat": "Situs lain mengirim permintaan atas nama korban",
        "vulnerability": "Tidak ada perlindungan CSRF",
        "risk": "Sedang",
        "control": "Flask-WTF menolak POST tanpa token CSRF yang sah",
        "status": "Diterapkan",
    },
    {
        "no": "7",
        "asset": "Input pengguna",
        "threat": "SQL injection atau XSS mengubah data dan tampilan",
        "vulnerability": "Query atau output tidak divalidasi",
        "risk": "Tinggi",
        "control": "SQLAlchemy memakai parameter terikat. Jinja meng-escape output. Form divalidasi",
        "status": "Diterapkan",
    },
    {
        "no": "8",
        "asset": "Cookie sesi",
        "threat": "Cookie dicuri lewat skrip atau permintaan lintas situs",
        "vulnerability": "Cookie sesi tanpa HttpOnly dan SameSite",
        "risk": "Sedang",
        "control": "HttpOnly, SameSite=Lax, masa sesi 8 jam, debugger dimatikan",
        "status": "Diterapkan",
    },
]

ZERO_TRUST_STEPS = [
    ("User", "Pengguna membuka KosManage dari peramban."),
    ("Authentication", "Identitas dicek lewat username dan password. Password dibandingkan dengan hash, bukan teks asli."),
    ("Authorization", "Setiap route memeriksa role. USER yang membuka URL admin ditolak di server."),
    ("Least Privilege", "USER hanya membaca. ADMIN mengelola data. Proses container bukan root."),
    ("Application", "Input divalidasi, CSRF dicek, dan aksi penting dicatat tanpa menyimpan rahasia."),
    ("Database", "Aplikasi mengakses SQLite lewat SQLAlchemy. Berkas database tidak dipublikasikan sebagai port."),
]


def clean_log(value):
    text = str(value).replace("\r", " ").replace("\n", " ")
    return text[:240]


def audit(action, detail):
    """Catat aktivitas penting. Jangan pernah mengirim password ke fungsi ini."""
    if has_request_context() and getattr(current_user, "is_authenticated", False):
        username = current_user.username
        ip_address = request.remote_addr or "-"
    else:
        username = "system"
        ip_address = "-"
    current_app.logger.info(
        "audit action=%s user=%s ip=%s detail=%s",
        clean_log(action),
        clean_log(username),
        clean_log(ip_address),
        clean_log(detail),
    )


def configure_logging(app):
    if app.config.get("TESTING"):
        app.logger.setLevel(logging.INFO)
        return

    app.logger.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    app.logger.handlers.clear()

    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    app.logger.addHandler(stream)

    log_dir = os.environ.get("LOG_DIR") or os.path.join(app.instance_path, "logs")
    os.makedirs(log_dir, exist_ok=True)
    file_handler = RotatingFileHandler(
        os.path.join(log_dir, "kosmanage.log"),
        maxBytes=512_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    app.logger.addHandler(file_handler)
    app.logger.propagate = False


def read_recent_logs(limit=80):
    log_dir = os.environ.get("LOG_DIR") or os.path.join(current_app.instance_path, "logs")
    path = os.path.join(log_dir, "kosmanage.log")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as handle:
        lines = handle.readlines()[-limit:]
    cleaned = []
    for line in lines:
        text = line.rstrip()
        lowered = text.lower()
        if ("pass" + "word=") in lowered or ("secret" + "_key=") in lowered:
            text = text.split("detail=", 1)[0] + "detail=[disembunyikan]"
        cleaned.append(text)
    return cleaned


def register_security(app):
    @app.after_request
    def apply_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "img-src 'self' data:; "
            "style-src 'self'; "
            "script-src 'self'; "
            "form-action 'self'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'; "
            "object-src 'none'"
        )
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(CSRFError)
    def handle_csrf(_error):
        app.logger.warning("audit action=csrf_rejected path=%s", request.path)
        return render_template("errors/400.html"), 400

    @app.errorhandler(403)
    def handle_forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def handle_not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(Exception)
    def handle_unexpected(error):
        if isinstance(error, HTTPException):
            return error
        app.logger.exception("unhandled_error path=%s", request.path)
        return render_template("errors/500.html"), 500
