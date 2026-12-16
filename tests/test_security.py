import logging
import re
from pathlib import Path

import pytest

from app import create_app
from app.extensions import db
from app.models import Room, User
from config import Config
from tests.conftest import ADMIN_PASSWORD, ADMIN_USERNAME, USER_PASSWORD, USER_USERNAME

ROOT = Path(__file__).resolve().parents[1]


def csrf_token(response):
    body = response.data
    match = re.search(br'name="csrf_token"[^>]*value="([^"]+)"', body)
    assert match, response.get_data(as_text=True)[:700]
    return match.group(1).decode()


def login(client, username, password):
    page = client.get("/login")
    return client.post(
        "/login",
        data={
            "username": username,
            "password": password,
            "csrf_token": csrf_token(page),
        },
        follow_redirects=True,
    )


def test_01_login_berhasil(client):
    page = client.get("/login")
    response = client.post(
        "/login",
        data={
            "username": ADMIN_USERNAME,
            "password": ADMIN_PASSWORD,
            "csrf_token": csrf_token(page),
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    cookie = response.headers.get("Set-Cookie", "")
    assert "kosmanage_session=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie

    dashboard = client.get("/dashboard")
    body = dashboard.get_data(as_text=True)
    assert dashboard.status_code == 200
    assert 'data-stat="rooms">2<' in body
    assert 'data-stat="occupied">1<' in body
    assert 'data-stat="available">1<' in body
    assert 'data-stat="tenants">1<' in body
    assert 'data-stat="payments">1<' in body
    assert 'data-stat="paid">1<' in body
    assert 'data-stat="unpaid">0<' in body


def test_02_password_salah(client, caplog):
    wrong_password = "SalahBanget99"
    with caplog.at_level(logging.WARNING, logger="app"):
        page = client.get("/login")
        response = client.post(
            "/login",
            data={
                "username": ADMIN_USERNAME,
                "password": wrong_password,
                "csrf_token": csrf_token(page),
            },
            follow_redirects=False,
        )
    body = response.get_data(as_text=True)
    assert response.status_code == 401
    assert "Username atau password salah." in body
    assert "login_failed" in caplog.text
    assert wrong_password not in caplog.text
    assert ADMIN_PASSWORD not in caplog.text

    protected = client.get("/dashboard")
    assert protected.status_code == 302
    assert "/login" in protected.headers["Location"]


def test_03_authorization_user_ditolak(client):
    login(client, USER_USERNAME, USER_PASSWORD)
    pages = ("/rooms/new", "/rooms/1/edit", "/tenants/new", "/payments/new", "/logs")
    for path in pages:
        response = client.get(path)
        assert response.status_code == 403, path
        assert "Access Denied" in response.get_data(as_text=True)

    page = client.get("/rooms")
    denied = client.post(
        "/rooms/1/delete",
        data={"csrf_token": csrf_token(page)},
        follow_redirects=False,
    )
    assert denied.status_code == 403
    assert "Access Denied" in denied.get_data(as_text=True)

    readable = client.get("/rooms")
    assert readable.status_code == 200
    assert "Tambah kamar" not in readable.get_data(as_text=True)



def test_04_secret_tidak_hardcode():
    scanned = [
        ROOT / "config.py",
        ROOT / "run.py",
        ROOT / "Dockerfile",
        ROOT / "docker-compose.yml",
    ]
    scanned.extend((ROOT / "app").rglob("*"))

    forbidden = re.compile(
        r"""(?i)(SECRET_KEY|ADMIN_PASSWORD|USER_PASSWORD|password)\s*=\s*['"][^'"]+['"]"""
    )

    for path in scanned:
        if "vendor" in path.parts or not path.is_file():
            continue

        if path.suffix not in {
            ".py", ".html", ".js", ".css", ".yml", ".txt", ".example", ""
        }:
            if path.name not in {
                "Dockerfile", "docker-compose.yml", "config.py", "run.py"
            }:
                continue

        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        assert not forbidden.search(text), path
        assert "admin123" not in text.lower()
        assert "KosAdmin#2026" not in text
        assert "KosStaf#2026" not in text

    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for key in ("SECRET_KEY", "ADMIN_PASSWORD", "USER_PASSWORD"):
        value = re.search(rf"^{key}=(.*)$", example, re.M).group(1)
        assert value.startswith("ubah-"), value

    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in dockerignore.split()
    assert "tests" in dockerignore.split()
    assert ".env" in gitignore.split()

    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "ENV SECRET_KEY" not in dockerfile
    assert "ENV ADMIN_PASSWORD" not in dockerfile

def test_05_container_non_root():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "python:3.12-slim-bookworm" in dockerfile
    assert re.search(r"(?m)^USER\s+appuser\s*$", dockerfile)
    assert not re.search(r"(?m)^USER\s+root\s*$", dockerfile)
    assert "HEALTHCHECK" in dockerfile
    assert "EXPOSE 5000" in dockerfile
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "kosmanage-data:/data" in compose
    assert "sqlite:////data/kosmanage.db" in compose
    assert '127.0.0.1:5000:5000' in compose
    assert "no-new-privileges:true" in compose
    assert "cap_drop:" in compose


def test_06_csrf_ditolak(client):
    login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    response = client.post(
        "/rooms/new",
        data={
            "room_number": "Z-900",
            "room_type": "Single",
            "monthly_rent": "900000",
            "facilities": "Kasur dan lemari",
        },
    )
    assert response.status_code == 400
    assert "CSRF" in response.get_data(as_text=True)
    with client.application.app_context():
        assert Room.query.filter_by(room_number="Z-900").first() is None


def test_07_password_disimpan_sebagai_hash(app):
    with app.app_context():
        admin = User.query.filter_by(username=ADMIN_USERNAME).first()
        assert admin.password_hash != ADMIN_PASSWORD
        assert not admin.password_hash.startswith(ADMIN_PASSWORD)
        assert admin.check_password(ADMIN_PASSWORD)
        assert "password" not in {column.name for column in User.__table__.columns}


def test_08_akses_anonim_diarahkan_ke_login(client):
    response = client.get("/rooms")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_09_secret_key_kosong_menolak_start(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)

    class EmptyConfig(Config):
        SECRET_KEY = ""
        TESTING = True
        SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(EmptyConfig)


def test_10_pencarian_tidak_menjalankan_sql_atau_skrip(client):
    login(client, USER_USERNAME, USER_PASSWORD)
    payload = "<script>alert(1)</script>"
    response = client.get("/rooms", query_string={"q": "' OR 1=1 -- " + payload})
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "A-101" not in body
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;" in body
