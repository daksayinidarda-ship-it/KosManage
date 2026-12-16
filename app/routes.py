from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload

from app.auth import roles_required
from app.extensions import db
from app.forms import LoginForm, PaymentForm, RoomForm, TenantForm
from app.models import Payment, Room, Tenant, User
from app.security import ASSESSMENT_MATRIX, ZERO_TRUST_STEPS, audit, clean_log, read_recent_logs
from app.services import (
    apply_payment,
    apply_tenant,
    page_number,
    refresh_room_status,
    room_choices,
    search_pattern,
    tenant_choices,
)

auth_bp = Blueprint("auth", __name__)
main_bp = Blueprint("main", __name__)
rooms_bp = Blueprint("rooms", __name__)
tenants_bp = Blueprint("tenants", __name__)
payments_bp = Blueprint("payments", __name__)


def safe_next(target):
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    return target


def register_routes(app):
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(rooms_bp)
    app.register_blueprint(tenants_bp)
    app.register_blueprint(payments_bp)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = LoginForm()
    next_url = safe_next(request.args.get("next") or request.form.get("next"))
    if form.validate_on_submit():
        username = clean_log(form.username.data.strip())
        user = User.query.filter_by(username=form.username.data.strip()).first()
        if user is None or not user.check_password(form.password.data):
            current_app_log_failure(username)
            flash("Username atau password salah.", "danger")
            return render_template("auth/login.html", form=form, next_url=next_url), 401
        login_user(user)
        from flask import session

        session.permanent = True
        audit("login_success", f"Masuk sebagai {user.role}")
        flash("Selamat datang kembali.", "success")
        return redirect(next_url or url_for("main.dashboard"))
    return render_template("auth/login.html", form=form, next_url=next_url)


def current_app_log_failure(username):
    from flask import current_app, request as incoming

    current_app.logger.warning(
        "audit action=login_failed user=%s ip=%s detail=Username atau password salah",
        username,
        clean_log(incoming.remote_addr or "-"),
    )


@auth_bp.route("/logout", methods=["POST"])
@roles_required("admin", "user")
def logout():
    username = current_user.username
    audit("logout", f"Pengguna {username} keluar")
    logout_user()
    flash("Anda sudah keluar.", "success")
    return redirect(url_for("auth.login"))


@main_bp.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    return redirect(url_for("auth.login"))


@main_bp.route("/health")
def health():
    return {"status": "ok"}, 200


@main_bp.route("/dashboard")
@roles_required("admin", "user")
def dashboard():
    stats = {
        "rooms": Room.query.count(),
        "occupied": Room.query.filter_by(status="terisi").count(),
        "available": Room.query.filter_by(status="tersedia").count(),
        "tenants": Tenant.query.count(),
        "payments": Payment.query.count(),
        "paid": Payment.query.filter_by(status="lunas").count(),
        "unpaid": Payment.query.filter_by(status="belum_lunas").count(),
    }
    income = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.status == "lunas")
        .scalar()
    )
    occupancy = round(stats["occupied"] / stats["rooms"] * 100) if stats["rooms"] else 0
    paid_rate = round(stats["paid"] / stats["payments"] * 100) if stats["payments"] else 0
    recent_payments = (
        Payment.query.options(joinedload(Payment.tenant))
        .order_by(Payment.created_at.desc(), Payment.id.desc())
        .limit(6)
        .all()
    )
    return render_template(
        "dashboard.html",
        stats=stats,
        income=income or 0,
        occupancy=occupancy,
        paid_rate=paid_rate,
        recent_payments=recent_payments,
    )


@main_bp.route("/security")
@roles_required("admin", "user")
def security_page():
    return render_template(
        "security.html",
        matrix=ASSESSMENT_MATRIX,
        steps=ZERO_TRUST_STEPS,
    )


@main_bp.route("/logs")
@roles_required("admin")
def logs():
    return render_template("logs.html", lines=read_recent_logs())


@rooms_bp.route("/rooms")
@roles_required("admin", "user")
def list_rooms():
    q = (request.args.get("q") or "").strip()[:50]
    status = request.args.get("status") or ""
    if status not in {"", "tersedia", "terisi"}:
        status = ""
    query = Room.query
    if q:
        pattern = search_pattern(q)
        query = query.filter(
            or_(
                Room.room_number.ilike(pattern, escape="\\"),
                Room.room_type.ilike(pattern, escape="\\"),
                Room.facilities.ilike(pattern, escape="\\"),
            )
        )
    if status:
        query = query.filter_by(status=status)
    pagination = query.order_by(Room.room_number.asc()).paginate(
        page=page_number(), per_page=8, error_out=False
    )
    return render_template("rooms/list.html", pagination=pagination, q=q, status=status)


@rooms_bp.route("/rooms/new", methods=["GET", "POST"])
@roles_required("admin")
def create_room():
    form = RoomForm()
    if form.validate_on_submit():
        room = Room(
            room_number=form.room_number.data.strip().upper(),
            room_type=form.room_type.data,
            monthly_rent=form.monthly_rent.data,
            facilities=form.facilities.data.strip(),
            status="tersedia",
        )
        db.session.add(room)
        db.session.commit()
        audit("create_room", f"Menambah kamar {room.room_number}")
        flash("Kamar berhasil ditambahkan.", "success")
        return redirect(url_for("rooms.list_rooms"))
    status_code = 400 if form.is_submitted() else 200
    return render_template("rooms/form.html", form=form, title="Tambah kamar", room=None), status_code


@rooms_bp.route("/rooms/<int:room_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def edit_room(room_id):
    room = db.get_or_404(Room, room_id)
    form = RoomForm(room_id=room.id, obj=room)
    if form.validate_on_submit():
        room.room_number = form.room_number.data.strip().upper()
        room.room_type = form.room_type.data
        room.monthly_rent = form.monthly_rent.data
        room.facilities = form.facilities.data.strip()
        refresh_room_status(room)
        db.session.commit()
        audit("update_room", f"Mengubah kamar {room.room_number}")
        flash("Data kamar berhasil diperbarui.", "success")
        return redirect(url_for("rooms.list_rooms"))
    if request.method == "GET":
        form.room_number.data = room.room_number
    status_code = 400 if form.is_submitted() else 200
    return render_template("rooms/form.html", form=form, title="Ubah kamar", room=room), status_code


@rooms_bp.route("/rooms/<int:room_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_room(room_id):
    room = db.get_or_404(Room, room_id)
    if Tenant.query.filter_by(room_id=room.id).first():
        flash("Kamar tidak dapat dihapus karena masih terhubung dengan data penghuni.", "danger")
        return redirect(url_for("rooms.list_rooms"))
    number = room.room_number
    db.session.delete(room)
    db.session.commit()
    audit("delete_room", f"Menghapus kamar {number}")
    flash("Kamar berhasil dihapus.", "success")
    return redirect(url_for("rooms.list_rooms"))


@tenants_bp.route("/tenants")
@roles_required("admin", "user")
def list_tenants():
    q = (request.args.get("q") or "").strip()[:50]
    query = Tenant.query.outerjoin(Room)
    if q:
        pattern = search_pattern(q)
        query = query.filter(
            or_(
                Tenant.full_name.ilike(pattern, escape="\\"),
                Tenant.phone.ilike(pattern, escape="\\"),
                Tenant.address.ilike(pattern, escape="\\"),
                Room.room_number.ilike(pattern, escape="\\"),
            )
        )
    pagination = query.order_by(Tenant.full_name.asc()).paginate(
        page=page_number(), per_page=8, error_out=False
    )
    return render_template("tenants/list.html", pagination=pagination, q=q)


@tenants_bp.route("/tenants/<int:tenant_id>")
@roles_required("admin", "user")
def tenant_detail(tenant_id):
    tenant = db.get_or_404(Tenant, tenant_id)
    payments = Payment.query.filter_by(tenant_id=tenant.id).order_by(Payment.period.desc()).all()
    return render_template("tenants/detail.html", tenant=tenant, payments=payments)


@tenants_bp.route("/tenants/new", methods=["GET", "POST"])
@roles_required("admin")
def create_tenant():
    form = TenantForm()
    form.room_id.choices = room_choices()
    if form.validate_on_submit():
        tenant = Tenant()
        error = apply_tenant(tenant, form)
        if error:
            flash(error, "danger")
            return render_template("tenants/form.html", form=form, title="Tambah penghuni"), 400
        audit("create_tenant", f"Menambah penghuni {tenant.full_name}")
        flash("Penghuni berhasil ditambahkan.", "success")
        return redirect(url_for("tenants.tenant_detail", tenant_id=tenant.id))
    status_code = 400 if form.is_submitted() else 200
    return render_template("tenants/form.html", form=form, title="Tambah penghuni"), status_code


@tenants_bp.route("/tenants/<int:tenant_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def edit_tenant(tenant_id):
    tenant = db.get_or_404(Tenant, tenant_id)
    form = TenantForm(obj=tenant)
    form.room_id.choices = room_choices()
    if request.method == "GET":
        form.room_id.data = tenant.room_id or 0
    if form.validate_on_submit():
        error = apply_tenant(tenant, form)
        if error:
            flash(error, "danger")
            return render_template("tenants/form.html", form=form, title="Ubah penghuni"), 400
        audit("update_tenant", f"Mengubah penghuni {tenant.full_name}")
        flash("Data penghuni berhasil diperbarui.", "success")
        return redirect(url_for("tenants.tenant_detail", tenant_id=tenant.id))
    status_code = 400 if form.is_submitted() else 200
    return render_template("tenants/form.html", form=form, title="Ubah penghuni"), status_code


@tenants_bp.route("/tenants/<int:tenant_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_tenant(tenant_id):
    tenant = db.get_or_404(Tenant, tenant_id)
    if Payment.query.filter_by(tenant_id=tenant.id).first():
        flash("Hapus riwayat pembayaran penghuni ini terlebih dahulu.", "danger")
        return redirect(url_for("tenants.tenant_detail", tenant_id=tenant.id))
    name = tenant.full_name
    room_id = tenant.room_id
    db.session.delete(tenant)
    db.session.flush()
    if room_id:
        refresh_room_status(db.session.get(Room, room_id))
    db.session.commit()
    audit("delete_tenant", f"Menghapus penghuni {name}")
    flash("Data penghuni berhasil dihapus.", "success")
    return redirect(url_for("tenants.list_tenants"))


@payments_bp.route("/payments")
@roles_required("admin", "user")
def list_payments():
    q = (request.args.get("q") or "").strip()[:50]
    status = request.args.get("status") or ""
    period = (request.args.get("period") or "").strip()
    if status not in {"", "lunas", "belum_lunas"}:
        status = ""
    if period and len(period) != 7:
        period = ""
    query = Payment.query.join(Tenant)
    if q:
        pattern = search_pattern(q)
        query = query.filter(
            or_(
                Tenant.full_name.ilike(pattern, escape="\\"),
                Payment.room_number.ilike(pattern, escape="\\"),
                Payment.period.ilike(pattern, escape="\\"),
            )
        )
    if status:
        query = query.filter(Payment.status == status)
    if period:
        query = query.filter(Payment.period == period)
    pagination = query.order_by(Payment.period.desc(), Payment.id.desc()).paginate(
        page=page_number(), per_page=8, error_out=False
    )
    return render_template(
        "payments/list.html",
        pagination=pagination,
        q=q,
        status=status,
        period=period,
    )


@payments_bp.route("/payments/new", methods=["GET", "POST"])
@roles_required("admin")
def create_payment():
    form = PaymentForm()
    choices, rent_map = tenant_choices()
    form.tenant_id.choices = choices
    if form.validate_on_submit():
        payment = Payment()
        error = apply_payment(payment, form)
        if error:
            flash(error, "danger")
            return render_template(
                "payments/form.html",
                form=form,
                title="Catat pembayaran",
                rent_map=rent_map,
            ), 400
        audit("create_payment", f"Mencatat pembayaran {payment.period} untuk penghuni {payment.tenant_id}")
        flash("Pembayaran berhasil dicatat.", "success")
        return redirect(url_for("payments.list_payments"))
    status_code = 400 if form.is_submitted() else 200
    return render_template(
        "payments/form.html",
        form=form,
        title="Catat pembayaran",
        rent_map=rent_map,
    ), status_code


@payments_bp.route("/payments/<int:payment_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def edit_payment(payment_id):
    payment = db.get_or_404(Payment, payment_id)
    form = PaymentForm(obj=payment)
    choices, rent_map = tenant_choices()
    form.tenant_id.choices = choices
    if form.validate_on_submit():
        error = apply_payment(payment, form)
        if error:
            flash(error, "danger")
            return render_template(
                "payments/form.html",
                form=form,
                title="Ubah pembayaran",
                rent_map=rent_map,
            ), 400
        audit("update_payment", f"Mengubah pembayaran {payment.period} untuk penghuni {payment.tenant_id}")
        flash("Pembayaran berhasil diperbarui.", "success")
        return redirect(url_for("payments.list_payments"))
    status_code = 400 if form.is_submitted() else 200
    return render_template(
        "payments/form.html",
        form=form,
        title="Ubah pembayaran",
        rent_map=rent_map,
    ), status_code


@payments_bp.route("/payments/<int:payment_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_payment(payment_id):
    payment = db.get_or_404(Payment, payment_id)
    label = f"{payment.period} penghuni {payment.tenant_id}"
    db.session.delete(payment)
    db.session.commit()
    audit("delete_payment", f"Menghapus pembayaran {label}")
    flash("Pembayaran berhasil dihapus.", "success")
    return redirect(url_for("payments.list_payments"))
