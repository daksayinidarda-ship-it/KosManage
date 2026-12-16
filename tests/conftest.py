from datetime import date

import pytest

from app import create_app
from app.extensions import db
from app.models import Payment, Room, Tenant, User
from config import Config

ADMIN_USERNAME = "admin"
USER_USERNAME = "staf"
ADMIN_PASSWORD = "AdminPass123!"
USER_PASSWORD = "UserPass123!"


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key-not-for-production"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = True


@pytest.fixture
def app():
    application = create_app(TestConfig)
    with application.app_context():
        admin = User(username=ADMIN_USERNAME, full_name="Nadia Prameswari", role="admin")
        admin.set_password(ADMIN_PASSWORD)
        staff = User(username=USER_USERNAME, full_name="Raka Wijaya", role="user")
        staff.set_password(USER_PASSWORD)
        available = Room(
            room_number="A-101",
            room_type="Single",
            monthly_rent=850000,
            facilities="Kasur, lemari, dan kipas",
            status="tersedia",
        )
        occupied = Room(
            room_number="A-102",
            room_type="Double",
            monthly_rent=1200000,
            facilities="Kasur double dan AC",
            status="terisi",
        )
        db.session.add_all([admin, staff, available, occupied])
        db.session.flush()
        tenant = Tenant(
            full_name="Siti Rahmawati",
            phone="081234567801",
            address="Jl. Kaliurang Km 5, Sleman",
            room_id=occupied.id,
            move_in_date=date(2026, 2, 1),
            status="aktif",
        )
        db.session.add(tenant)
        db.session.flush()
        db.session.add(
            Payment(
                tenant_id=tenant.id,
                room_number="A-102",
                period="2026-12",
                amount=1200000,
                paid_on=date(2026, 12, 4),
                status="lunas",
            )
        )
        db.session.commit()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()
