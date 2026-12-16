from datetime import datetime

from flask_login import UserMixin
from sqlalchemy import CheckConstraint, Index, UniqueConstraint, text
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'user')", name="ck_user_role"),
    )

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(512), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self):
        return self.role == "admin"


class Room(db.Model):
    __tablename__ = "rooms"
    __table_args__ = (
        CheckConstraint("status IN ('tersedia', 'terisi')", name="ck_room_status"),
        CheckConstraint("monthly_rent > 0", name="ck_room_rent"),
    )

    id = db.Column(db.Integer, primary_key=True)
    room_number = db.Column(db.String(10), unique=True, nullable=False, index=True)
    room_type = db.Column(db.String(30), nullable=False)
    monthly_rent = db.Column(db.Integer, nullable=False)
    facilities = db.Column(db.String(300), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="tersedia", index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    tenants = db.relationship("Tenant", back_populates="room")


class Tenant(db.Model):
    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint("status IN ('aktif', 'nonaktif')", name="ck_tenant_status"),
        Index(
            "uq_active_tenant_room",
            "room_id",
            unique=True,
            sqlite_where=text("status = 'aktif' AND room_id IS NOT NULL"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False, index=True)
    phone = db.Column(db.String(20), nullable=False)
    address = db.Column(db.String(200), nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="RESTRICT"))
    move_in_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="aktif", index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    room = db.relationship("Room", back_populates="tenants")
    payments = db.relationship("Payment", back_populates="tenant")


class Payment(db.Model):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("tenant_id", "period", name="uq_payment_tenant_period"),
        CheckConstraint("status IN ('lunas', 'belum_lunas')", name="ck_payment_status"),
        CheckConstraint("amount > 0", name="ck_payment_amount"),
    )

    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(
        db.Integer,
        db.ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    room_number = db.Column(db.String(10), nullable=False)
    period = db.Column(db.String(7), nullable=False, index=True)
    amount = db.Column(db.Integer, nullable=False)
    paid_on = db.Column(db.Date)
    status = db.Column(db.String(20), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    tenant = db.relationship("Tenant", back_populates="payments")
