import datetime

import pytest
from pydantic import ValidationError

from app.models import BookingCreate, Service, WorkingHours

pytestmark = pytest.mark.unit


def build_payload(**overrides) -> dict:
    data = {
        "service_id": 1,
        "customer_name": "María José Pérez",
        "customer_phone": "612345678",
        "date": datetime.date(2026, 6, 2),
        "start_time": "10:30",
        "notes": "Corte con degradado",
    }
    data.update(overrides)
    return data


def test_booking_create_valid_and_normalizes_name():
    booking = BookingCreate(
        **build_payload(customer_name="  María   José  Ñúñez  ", notes=None)
    )

    assert booking.service_id == 1
    assert booking.customer_name == "María José Ñúñez"
    assert booking.customer_phone == "612345678"
    assert booking.date == datetime.date(2026, 6, 2)
    assert booking.start_time == "10:30"
    assert booking.notes is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"customer_name": "Al"},  # Longitud mínima (2)
        {"customer_name": "a" * 100},  # Longitud máxima (100)
        {"customer_phone": "123456"},  # Mínimo 6 dígitos
        {"customer_phone": "1" * 20},  # Máximo 20 dígitos
        {"start_time": "00:00"},  # Límite inferior HH:MM
        {"start_time": "23:59"},  # Límite superior HH:MM
        {"date": "2026-06-02"},  # Fecha como string ISO
        {"notes": "x" * 300},  # Longitud máxima de notas (300)
    ],
)
def test_booking_create_valid_boundary_values(overrides):
    booking = BookingCreate(**build_payload(**overrides))
    assert booking is not None


@pytest.mark.parametrize(
    "invalid_name",
    [
        "",
        "   ",
        "A",
        " A ",
        "Juan123",
        "Ana-María",
        "Ana_Maria",
        "Carlos!",
        "a" * 101,
    ],
)
def test_booking_create_rejects_invalid_customer_name(invalid_name):
    with pytest.raises(ValidationError):
        BookingCreate(**build_payload(customer_name=invalid_name))


@pytest.mark.parametrize(
    "invalid_phone",
    [
        "",
        "12345",  # Menos de 6 dígitos
        "1" * 21,  # Más de 20 dígitos
        "612 345 678",  # Con espacios
        "+34612345678",  # Con prefijo '+'
        "612-345-678",  # Con guiones
        "61234a678",  # Con letras
    ],
)
def test_booking_create_rejects_invalid_customer_phone(invalid_phone):
    with pytest.raises(ValidationError):
        BookingCreate(**build_payload(customer_phone=invalid_phone))


@pytest.mark.parametrize("invalid_service_id", [0, -1])
def test_booking_create_rejects_non_positive_service_id(invalid_service_id):
    with pytest.raises(ValidationError):
        BookingCreate(**build_payload(service_id=invalid_service_id))


@pytest.mark.parametrize(
    "invalid_time",
    [
        "9:30",  # Falta cero inicial
        "24:00",  # Hora fuera de rango
        "12:60",  # Minuto fuera de rango
        "10:30:00",  # Incluye segundos
        "ab:cd",
        "",
    ],
)
def test_booking_create_rejects_invalid_start_time(invalid_time):
    with pytest.raises(ValidationError):
        BookingCreate(**build_payload(start_time=invalid_time))


@pytest.mark.parametrize("invalid_date", ["2026-02-30", "02-06-2026", "no-es-fecha"])
def test_booking_create_rejects_invalid_date(invalid_date):
    with pytest.raises(ValidationError):
        BookingCreate(**build_payload(date=invalid_date))


def test_booking_create_rejects_notes_over_max_length():
    with pytest.raises(ValidationError):
        BookingCreate(**build_payload(notes="x" * 301))


def test_service_and_working_hours_constraints():
    service = Service(id=1, name="Prueba", price=0.0, duration_minutes=15)
    assert service.active is True
    assert service.description == ""

    with pytest.raises(ValidationError):
        Service(id=1, name="Gratis negativo", price=-1.0, duration_minutes=15)

    with pytest.raises(ValidationError):
        Service(id=1, name="Duración cero", price=10.0, duration_minutes=0)

    with pytest.raises(ValidationError):
        WorkingHours(id=1, day_of_week=-1)

    with pytest.raises(ValidationError):
        WorkingHours(id=1, day_of_week=7)