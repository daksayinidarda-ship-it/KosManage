from flask_wtf import FlaskForm
from wtforms import DateField, IntegerField, PasswordField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, Regexp, ValidationError

from app.models import Room


def reject_markup(_form, field):
    if field.data and ("<" in field.data or ">" in field.data):
        raise ValidationError("Karakter < dan > tidak diperbolehkan.")


class LoginForm(FlaskForm):
    username = StringField(
        "Username",
        validators=[DataRequired(message="Username wajib diisi."), Length(min=3, max=50)],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(message="Password wajib diisi."), Length(min=8, max=128)],
    )
    submit = SubmitField("Masuk")


class RoomForm(FlaskForm):
    room_number = StringField(
        "Nomor kamar",
        validators=[
            DataRequired(message="Nomor kamar wajib diisi."),
            Length(min=1, max=10),
            Regexp(r"^[A-Za-z0-9\-]+$", message="Gunakan huruf, angka, atau tanda hubung."),
            reject_markup,
        ],
    )
    room_type = SelectField(
        "Tipe kamar",
        choices=[("Single", "Single"), ("Double", "Double"), ("Deluxe", "Deluxe")],
        validators=[DataRequired(message="Tipe kamar wajib dipilih.")],
    )
    monthly_rent = IntegerField(
        "Harga sewa per bulan",
        validators=[
            DataRequired(message="Harga sewa wajib diisi."),
            NumberRange(min=100_000, max=20_000_000, message="Harga sewa antara Rp 100.000 dan Rp 20.000.000."),
        ],
    )
    facilities = TextAreaField(
        "Fasilitas",
        validators=[
            DataRequired(message="Fasilitas wajib diisi."),
            Length(min=3, max=300),
            reject_markup,
        ],
    )
    submit = SubmitField("Simpan")

    def __init__(self, room_id=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.room_id = room_id

    def validate_room_number(self, field):
        number = field.data.strip().upper()
        field.data = number
        existing = Room.query.filter_by(room_number=number).first()
        if existing and existing.id != self.room_id:
            raise ValidationError("Nomor kamar sudah digunakan.")


class TenantForm(FlaskForm):
    full_name = StringField(
        "Nama lengkap",
        validators=[
            DataRequired(message="Nama wajib diisi."),
            Length(min=3, max=100),
            Regexp(r"^[A-Za-z .'\-]+$", message="Nama hanya boleh berisi huruf, spasi, titik, atau tanda hubung."),
            reject_markup,
        ],
    )
    phone = StringField(
        "Nomor HP",
        validators=[
            DataRequired(message="Nomor HP wajib diisi."),
            Regexp(r"^(?:\+62|0)[0-9]{9,13}$", message="Gunakan nomor Indonesia, contoh 081234567890."),
        ],
    )
    address = TextAreaField(
        "Alamat",
        validators=[
            DataRequired(message="Alamat wajib diisi."),
            Length(min=5, max=200),
            reject_markup,
        ],
    )
    room_id = SelectField("Kamar", coerce=int, validators=[Optional()])
    move_in_date = DateField(
        "Tanggal masuk",
        format="%Y-%m-%d",
        validators=[DataRequired(message="Tanggal masuk wajib diisi.")],
        render_kw={"type": "date"},
    )
    status = SelectField(
        "Status penghuni",
        choices=[("aktif", "Aktif"), ("nonaktif", "Nonaktif")],
        validators=[DataRequired()],
    )
    submit = SubmitField("Simpan")


class PaymentForm(FlaskForm):
    tenant_id = SelectField("Penghuni", coerce=int, validators=[DataRequired(message="Penghuni wajib dipilih.")])
    period = StringField(
        "Periode pembayaran",
        validators=[
            DataRequired(message="Periode wajib diisi."),
            Regexp(r"^\d{4}-(0[1-9]|1[0-2])$", message="Periode harus berformat YYYY-MM."),
        ],
        render_kw={"type": "month"},
    )
    amount = IntegerField(
        "Nominal pembayaran",
        validators=[
            DataRequired(message="Nominal wajib diisi."),
            NumberRange(min=1000, max=50_000_000, message="Nominal tidak valid."),
        ],
        render_kw={"id": "payment-amount"},
    )
    paid_on = DateField(
        "Tanggal pembayaran",
        format="%Y-%m-%d",
        validators=[Optional()],
        render_kw={"type": "date"},
    )
    status = SelectField(
        "Status pembayaran",
        choices=[("lunas", "Lunas"), ("belum_lunas", "Belum Lunas")],
        validators=[DataRequired()],
    )
    submit = SubmitField("Simpan")

    def validate_paid_on(self, field):
        if self.status.data == "lunas" and not field.data:
            raise ValidationError("Tanggal pembayaran wajib diisi jika status Lunas.")
