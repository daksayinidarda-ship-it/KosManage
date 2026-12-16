import os
from datetime import date, datetime

from flask import current_app

from app.extensions import db
from app.models import Payment, Room, Tenant, User
from app.services import refresh_all_rooms


def _required_env(name):
    value = os.environ.get(name, "")
    if not value.strip():
        raise RuntimeError(
            f"{name} belum diatur. Salin .env.example menjadi .env lalu isi nilainya."
        )
    return value.strip()


def sync_demo_users():
    """Akun demo selalu mengikuti environment. Password tidak ditulis di kode."""
    accounts = [
        ("admin", "ADMIN_USERNAME", "ADMIN_PASSWORD", "ADMIN_FULL_NAME", "Administrator Kos"),
        ("user", "USER_USERNAME", "USER_PASSWORD", "USER_FULL_NAME", "Staf Kos"),
    ]
    resolved = []
    for role, user_key, pass_key, name_key, default_name in accounts:
        username = _required_env(user_key)
        password = os.environ.get(pass_key, "")
        full_name = os.environ.get(name_key, "").strip() or default_name
        if len(password) < 8:
            raise RuntimeError(f"{pass_key} minimal 8 karakter.")
        resolved.append((role, username, password, full_name))

    if resolved[0][1].lower() == resolved[1][1].lower():
        raise RuntimeError("ADMIN_USERNAME dan USER_USERNAME harus berbeda.")

    for role, username, password, full_name in resolved:
        user = User.query.filter_by(role=role).first()
        if user is None:
            user = User(role=role, username=username, full_name=full_name)
            db.session.add(user)
        else:
            user.username = username
            user.full_name = full_name
        user.set_password(password)
    db.session.commit()
    current_app.logger.info("audit action=sync_accounts user=system detail=Akun demo diselaraskan dari environment")


def seed_demo_business_data():
    rooms = [
        ("A-101", "Single", 850_000, "Kasur single, lemari, kipas, Wi-Fi bersama, kamar mandi luar"),
        ("A-102", "Single", 850_000, "Kasur single, lemari, kipas, meja kecil, Wi-Fi bersama"),
        ("A-103", "Double", 1_200_000, "Kasur double, lemari, AC, kamar mandi dalam, Wi-Fi"),
        ("A-104", "Double", 1_200_000, "Kasur double, lemari, AC, meja belajar, kamar mandi dalam"),
        ("A-105", "Deluxe", 1_500_000, "Kasur queen, AC, kamar mandi dalam, meja belajar, lemari besar"),
        ("B-201", "Single", 900_000, "Kasur single, kipas, lemari, jendela depan, Wi-Fi bersama"),
        ("B-202", "Single", 900_000, "Kasur single, kipas, lemari, akses tangga utama"),
        ("B-203", "Deluxe", 1_600_000, "Kasur queen, AC, water heater, meja kerja, kamar mandi dalam"),
    ]
    for number, room_type, rent, facilities in rooms:
        db.session.add(
            Room(
                room_number=number,
                room_type=room_type,
                monthly_rent=rent,
                facilities=facilities,
                status="tersedia",
            )
        )
    db.session.flush()
    room_by_number = {room.room_number: room for room in Room.query.all()}

    tenants = [
        ("Siti Rahmawati", "081234567801", "Jl. Kaliurang Km 5, Sleman", "A-101", date(2026, 2, 1), "aktif"),
        ("Rafi Hidayat", "081234567802", "Jl. Gejayan No. 18, Sleman", "A-102", date(2026, 1, 15), "nonaktif"),
        ("Budi Santoso", "081298765403", "Perumahan Griya Asri B-4, Sleman", "A-103", date(2026, 3, 1), "aktif"),
        ("Dewi Lestari", "081367890124", "Jl. Affandi No. 9, Sleman", "A-105", date(2026, 4, 10), "aktif"),
        ("Andi Pratama", "082145678903", "Jl. Colombo No. 22, Yogyakarta", "B-201", date(2026, 5, 2), "aktif"),
        ("Maya Kusuma", "085278901234", "Jl. Damai No. 7, Sleman", "B-203", date(2026, 6, 12), "aktif"),
    ]
    tenant_by_name = {}
    for full_name, phone, address, room_number, move_in, status in tenants:
        tenant = Tenant(
            full_name=full_name,
            phone=phone,
            address=address,
            room_id=room_by_number[room_number].id,
            move_in_date=move_in,
            status=status,
        )
        db.session.add(tenant)
        tenant_by_name[full_name] = tenant
    db.session.flush()
    refresh_all_rooms()

    active_names = ["Siti Rahmawati", "Budi Santoso", "Dewi Lestari", "Andi Pratama", "Maya Kusuma"]
    for name in active_names:
        tenant = tenant_by_name[name]
        rent = tenant.room.monthly_rent
        for month, status, paid in (
            (10, "lunas", date(2026, 10, 5)),
            (11, "lunas", date(2026, 11, 5)),
            (12, "lunas" if name not in {"Andi Pratama", "Maya Kusuma"} else "belum_lunas", date(2026, 12, 4)),
        ):
            paid_on = paid if status == "lunas" else None
            db.session.add(
                Payment(
                    tenant_id=tenant.id,
                    room_number=tenant.room.room_number,
                    period=f"2026-{month:02d}",
                    amount=rent,
                    paid_on=paid_on,
                    status=status,
                    created_at=datetime(2026, month, 5, 9, 0),
                )
            )

    former = tenant_by_name["Rafi Hidayat"]
    db.session.add(
        Payment(
            tenant_id=former.id,
            room_number="A-102",
            period="2026-09",
            amount=850_000,
            paid_on=date(2026, 9, 6),
            status="lunas",
            created_at=datetime(2026, 9, 6, 9, 0),
        )
    )
    db.session.commit()


def seed_database():
    sync_demo_users()
    if Room.query.count() == 0:
        seed_demo_business_data()
        current_app.logger.info(
            "audit action=seed_demo user=system detail=Data kamar, penghuni, dan pembayaran demo dibuat"
        )
