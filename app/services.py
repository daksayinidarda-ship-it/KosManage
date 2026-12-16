from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Payment, Room, Tenant


def search_pattern(term):
    cleaned = term.strip()[:50]
    cleaned = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{cleaned}%"


def refresh_room_status(room):
    """Status kamar mengikuti penghuni aktif, bukan isian manual."""
    if room is None:
        return
    active = Tenant.query.filter_by(room_id=room.id, status="aktif").count()
    room.status = "terisi" if active else "tersedia"


def refresh_all_rooms():
    for room in Room.query.all():
        refresh_room_status(room)


def room_choices():
    rooms = Room.query.order_by(Room.room_number.asc()).all()
    choices = [(0, "Tidak menempati kamar")]
    for room in rooms:
        label = "Tersedia" if room.status == "tersedia" else "Terisi"
        choices.append((room.id, f"{room.room_number} · {room.room_type} · {label}"))
    return choices


def tenant_choices():
    tenants = Tenant.query.order_by(Tenant.full_name.asc()).all()
    choices = []
    rent_map = {}
    for tenant in tenants:
        room_label = tenant.room.room_number if tenant.room else "tanpa kamar"
        choices.append((tenant.id, f"{tenant.full_name} · {room_label}"))
        rent_map[str(tenant.id)] = tenant.room.monthly_rent if tenant.room else ""
    return choices, rent_map


def apply_tenant(tenant, form):
    room_id = form.room_id.data or None
    if room_id == 0:
        room_id = None
    status = form.status.data
    if status == "aktif" and room_id is None:
        return "Penghuni aktif wajib menempati satu kamar."

    if status == "aktif" and room_id is not None:
        conflict = Tenant.query.filter_by(room_id=room_id, status="aktif")
        if tenant.id:
            conflict = conflict.filter(Tenant.id != tenant.id)
        conflict = conflict.first()
        if conflict:
            return f"Kamar ini sudah ditempati oleh {conflict.full_name}."

    previous_room_id = tenant.room_id
    tenant.full_name = form.full_name.data.strip()
    tenant.phone = form.phone.data.strip()
    tenant.address = form.address.data.strip()
    tenant.room_id = room_id
    tenant.move_in_date = form.move_in_date.data
    tenant.status = status
    db.session.add(tenant)
    try:
        db.session.flush()
        if previous_room_id and previous_room_id != room_id:
            refresh_room_status(db.session.get(Room, previous_room_id))
        if room_id:
            refresh_room_status(db.session.get(Room, room_id))
        elif previous_room_id:
            refresh_room_status(db.session.get(Room, previous_room_id))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return "Kamar ini sudah memiliki penghuni aktif."
    return None


def apply_payment(payment, form):
    tenant = db.session.get(Tenant, form.tenant_id.data)
    if tenant is None:
        return "Penghuni tidak ditemukan."

    duplicate = Payment.query.filter_by(tenant_id=tenant.id, period=form.period.data.strip())
    if payment.id:
        duplicate = duplicate.filter(Payment.id != payment.id)
    if duplicate.first():
        return "Pembayaran untuk penghuni dan periode yang sama sudah ada."

    payment.tenant_id = tenant.id
    payment.room_number = tenant.room.room_number if tenant.room else "-"
    payment.period = form.period.data.strip()
    payment.amount = form.amount.data
    payment.status = form.status.data
    payment.paid_on = form.paid_on.data
    db.session.add(payment)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return "Pembayaran untuk penghuni dan periode yang sama sudah ada."
    return None


def page_number():
    from flask import request

    page = request.args.get("page", 1, type=int)
    if not page or page < 1:
        return 1
    return page
