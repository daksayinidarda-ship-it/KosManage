from sqlalchemy import text

from app.extensions import db
from app.models import Room, Tenant
from tests.conftest import ADMIN_PASSWORD, ADMIN_USERNAME, USER_PASSWORD, USER_USERNAME
from tests.test_security import csrf_token, login


def post_form(client, path, payload):
    page = client.get(path)
    payload = dict(payload)
    payload["csrf_token"] = csrf_token(page)
    return client.post(path, data=payload, follow_redirects=True)


def test_admin_mengelola_kamar_dan_status_mengikuti_penghuni(client, app):
    login(client, ADMIN_USERNAME, ADMIN_PASSWORD)
    created = post_form(
        client,
        "/rooms/new",
        {
            "room_number": "c-301",
            "room_type": "Deluxe",
            "monthly_rent": "1500000",
            "facilities": "AC, lemari, dan meja belajar",
        },
    )
    assert created.status_code == 200
    assert "C-301" in created.get_data(as_text=True)

    with app.app_context():
        room = Room.query.filter_by(room_number="C-301").one()
        assert room.status == "tersedia"
        room_id = room.id

    duplicate = post_form(
        client,
        "/rooms/new",
        {
            "room_number": "C-301",
            "room_type": "Single",
            "monthly_rent": "900000",
            "facilities": "Kasur dan lemari",
        },
    )
    assert duplicate.status_code == 400
    assert "sudah digunakan" in duplicate.get_data(as_text=True)

    tenant = post_form(
        client,
        "/tenants/new",
        {
            "full_name": "Dewi Lestari",
            "phone": "081367890124",
            "address": "Jl. Affandi No. 9, Sleman",
            "room_id": str(room_id),
            "move_in_date": "2026-04-10",
            "status": "aktif",
        },
    )
    assert tenant.status_code == 200
    assert "Dewi Lestari" in tenant.get_data(as_text=True)

    with app.app_context():
        room = db.session.get(Room, room_id)
        assert room.status == "terisi"

    conflict = post_form(
        client,
        "/tenants/new",
        {
            "full_name": "Budi Santoso",
            "phone": "081298765403",
            "address": "Perumahan Griya Asri B-4",
            "room_id": str(room_id),
            "move_in_date": "2026-05-01",
            "status": "aktif",
        },
    )
    assert conflict.status_code == 400
    assert "sudah ditempati" in conflict.get_data(as_text=True)

    with app.app_context():
        tenant_row = Tenant.query.filter_by(full_name="Dewi Lestari").one()
        tenant_id = tenant_row.id

    payment = post_form(
        client,
        "/payments/new",
        {
            "tenant_id": str(tenant_id),
            "period": "2026-11",
            "amount": "1500000",
            "paid_on": "2026-11-05",
            "status": "lunas",
        },
    )
    assert payment.status_code == 200
    assert "2026-11" in payment.get_data(as_text=True)

    duplicate_payment = post_form(
        client,
        "/payments/new",
        {
            "tenant_id": str(tenant_id),
            "period": "2026-11",
            "amount": "1500000",
            "paid_on": "2026-11-06",
            "status": "lunas",
        },
    )
    assert duplicate_payment.status_code == 400
    assert "periode yang sama" in duplicate_payment.get_data(as_text=True)

    edited = post_form(
        client,
        f"/rooms/{room_id}/edit",
        {
            "room_number": "C-301",
            "room_type": "Deluxe",
            "monthly_rent": "1550000",
            "facilities": "AC, lemari, meja belajar, dan Wi-Fi",
        },
    )
    assert "Rp 1.550.000" in edited.get_data(as_text=True)


def test_user_hanya_dapat_membaca(client):
    login(client, USER_USERNAME, USER_PASSWORD)
    for path in ("/dashboard", "/rooms", "/tenants", "/payments", "/security"):
        response = client.get(path)
        assert response.status_code == 200, path

    detail = client.get("/tenants/1")
    assert detail.status_code == 200
    assert "Siti Rahmawati" in detail.get_data(as_text=True)
    assert "Ubah data" not in detail.get_data(as_text=True)

    filtered = client.get("/payments", query_string={"status": "lunas", "period": "2026-12"})
    body = filtered.get_data(as_text=True)
    assert filtered.status_code == 200
    assert "Siti Rahmawati" in body
    assert "Catat pembayaran" not in body


def test_filter_kamar_tersedia(client):
    login(client, USER_USERNAME, USER_PASSWORD)
    response = client.get("/rooms", query_string={"status": "tersedia", "q": "A-101"})
    body = response.get_data(as_text=True)
    assert "A-101" in body
    assert "A-102" not in body


def test_sqlite_foreign_key_aktif(app):
    with app.app_context():
        enabled = db.session.execute(text("PRAGMA foreign_keys")).scalar()
        assert enabled == 1
        assert {table.name for table in db.metadata.sorted_tables} >= {
            "users",
            "rooms",
            "tenants",
            "payments",
        }
