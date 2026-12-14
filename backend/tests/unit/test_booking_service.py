import datetime

import pytest
from freezegun import freeze_time

from app.booking_service import (
    CODE_ALPHABET,
    BookingError,
    BookingService,
    ConflictError,
    NotFoundError,
)
from app.models import BookingCreate, BookingStatus, WorkingHours

pytestmark = pytest.mark.unit


def make_booking_input(**overrides) -> BookingCreate:
    data = {
        "service_id": 1,  # Corte de pelo (30 min)
        "customer_name": "Carlos Ruiz",
        "customer_phone": "612345678",
        "date": datetime.date(2026, 6, 2),  # Martes
        "start_time": "10:00",
        "notes": "  Sin patillas  ",
    }
    data.update(overrides)
    return BookingCreate(**data)


# --- Consultas básicas y utilidades ---


def test_list_services_and_working_hours(booking_service: BookingService):
    assert len(booking_service.list_services()) == 3
    assert len(booking_service.list_working_hours()) == 7


def test_shifts_for_day_all_combinations():
    closed = WorkingHours(id=1, day_of_week=6, is_closed=True)
    morning_only = WorkingHours(
        id=2, day_of_week=5, morning_open="09:30", morning_close="14:00"
    )
    afternoon_only = WorkingHours(
        id=3, day_of_week=0, afternoon_open="16:00", afternoon_close="20:00"
    )
    both = WorkingHours(
        id=4,
        day_of_week=1,
        morning_open="09:30",
        morning_close="13:30",
        afternoon_open="16:00",
        afternoon_close="20:00",
    )

    assert BookingService._shifts_for_day(closed) == []
    assert BookingService._shifts_for_day(morning_only) == [(570, 840)]
    assert BookingService._shifts_for_day(afternoon_only) == [(960, 1200)]
    assert BookingService._shifts_for_day(both) == [(570, 810), (960, 1200)]


def test_generate_unique_code_format_retry_and_exhaustion(
    booking_service: BookingService, monkeypatch: pytest.MonkeyPatch
):
    code = booking_service._generate_unique_code()
    assert code.startswith("CITA-")
    suffix = code.removeprefix("CITA-")
    assert len(suffix) == 6
    assert all(ch in CODE_ALPHABET for ch in suffix)

    # Reintento tras una colisión inicial
    attempts = iter([True, False])
    monkeypatch.setattr(booking_service.db, "booking_code_exists", lambda _: next(attempts))
    assert booking_service._generate_unique_code().startswith("CITA-")

    # Fallo tras agotar los 10 intentos
    monkeypatch.setattr(booking_service.db, "booking_code_exists", lambda _: True)
    with pytest.raises(RuntimeError):
        booking_service._generate_unique_code()


# --- Disponibilidad de horarios ---


@freeze_time("2026-06-01 09:00:00")  # Lunes
def test_availability_invalid_or_inactive_service_raises_not_found(
    booking_service: BookingService,
):
    with pytest.raises(NotFoundError):
        booking_service.get_available_slots(datetime.date(2026, 6, 2), service_id=999)

    with booking_service.db.get_connection() as conn:
        conn.execute("UPDATE services SET active = 0 WHERE id = 2")

    with pytest.raises(NotFoundError):
        booking_service.get_available_slots(datetime.date(2026, 6, 2), service_id=2)


@freeze_time("2026-06-01 09:00:00")
def test_availability_returns_empty_for_past_closed_or_missing_schedule(
    booking_service: BookingService,
):
    past = booking_service.get_available_slots(datetime.date(2026, 5, 31), service_id=1)
    sunday = booking_service.get_available_slots(datetime.date(2026, 6, 7), service_id=1)

    assert past.available_slots == []
    assert sunday.available_slots == []

    # Día sin registro en working_hours
    with booking_service.db.get_connection() as conn:
        conn.execute("DELETE FROM working_hours WHERE day_of_week = 1")

    missing = booking_service.get_available_slots(datetime.date(2026, 6, 2), service_id=1)
    assert missing.available_slots == []


@freeze_time("2026-06-01 09:00:00")
@pytest.mark.parametrize(
    ("service_id", "expected_duration", "expected_count", "last_morning", "last_afternoon"),
    [
        (1, 30, 30, "13:00", "19:30"),  # Corte de pelo
        (2, 20, 30, "13:00", "19:30"),  # Barba (13:15+20=13:35 > 13:30)
        (3, 45, 28, "12:45", "19:15"),  # Corte + Barba
    ],
)
def test_availability_future_weekday_respects_duration_and_shifts(
    booking_service: BookingService,
    service_id: int,
    expected_duration: int,
    expected_count: int,
    last_morning: str,
    last_afternoon: str,
):
    result = booking_service.get_available_slots(datetime.date(2026, 6, 2), service_id=service_id)

    assert result.duration_minutes == expected_duration
    assert len(result.available_slots) == expected_count
    assert result.available_slots[0] == "09:30"
    assert last_morning in result.available_slots
    assert "13:15" not in result.available_slots
    assert "16:00" in result.available_slots
    assert result.available_slots[-1] == last_afternoon


@freeze_time("2026-06-01 09:00:00")
def test_availability_saturday_morning_only(booking_service: BookingService):
    result = booking_service.get_available_slots(datetime.date(2026, 6, 6), service_id=1)

    assert len(result.available_slots) == 17
    assert result.available_slots[0] == "09:30"
    assert result.available_slots[-1] == "13:30"
    assert all(slot < "14:00" for slot in result.available_slots)


@freeze_time("2026-06-01 10:00:00")  # Lunes a las 10:00 exactas
def test_availability_today_excludes_past_and_current_exact_slot(
    booking_service: BookingService,
):
    result = booking_service.get_available_slots(datetime.date(2026, 6, 1), service_id=1)

    assert "09:30" not in result.available_slots
    assert "09:45" not in result.available_slots
    assert "10:00" not in result.available_slots  # slot_dt <= now
    assert result.available_slots[0] == "10:15"
    assert len(result.available_slots) == 27


@freeze_time("2026-06-01 09:00:00")
def test_availability_excludes_confirmed_overlaps_and_releases_cancelled(
    booking_service: BookingService,
):
    booking = booking_service.create_booking(
        make_booking_input(date=datetime.date(2026, 6, 3), start_time="10:00", service_id=1)
    )

    # Para Corte (30 min): bloquea 09:45, 10:00 y 10:15; mantiene 09:30 y 10:30
    slots_cut = booking_service.get_available_slots(datetime.date(2026, 6, 3), service_id=1)
    assert "09:30" in slots_cut.available_slots
    assert "09:45" not in slots_cut.available_slots
    assert "10:00" not in slots_cut.available_slots
    assert "10:15" not in slots_cut.available_slots
    assert "10:30" in slots_cut.available_slots

    # Para Barba (20 min): 09:45-10:05 también solapa con 10:00-10:30
    slots_beard = booking_service.get_available_slots(datetime.date(2026, 6, 3), service_id=2)
    assert "09:45" not in slots_beard.available_slots
    assert "10:30" in slots_beard.available_slots

    # Al cancelar la cita, el hueco vuelve a quedar libre inmediatamente
    booking_service.cancel_booking(booking.booking_code)
    slots_after = booking_service.get_available_slots(datetime.date(2026, 6, 3), service_id=1)
    assert {"09:45", "10:00", "10:15"}.issubset(slots_after.available_slots)


# --- Creación y consulta de reservas ---


@freeze_time("2026-06-01 09:00:00")
def test_create_booking_success_with_and_without_notes(booking_service: BookingService):
    created = booking_service.create_booking(make_booking_input())

    assert created.booking_code.startswith("CITA-")
    assert created.start_time == "10:00"
    assert created.end_time == "10:30"
    assert created.status == BookingStatus.CONFIRMED
    assert created.notes == "Sin patillas"

    second = booking_service.create_booking(
        make_booking_input(start_time="10:30", notes=None)
    )
    assert second.notes is None


@freeze_time("2026-06-01 09:00:00")
def test_create_booking_invalid_or_inactive_service_raises_not_found(
    booking_service: BookingService,
):
    with pytest.raises(NotFoundError):
        booking_service.create_booking(make_booking_input(service_id=999))

    with booking_service.db.get_connection() as conn:
        conn.execute("UPDATE services SET active = 0 WHERE id = 1")

    with pytest.raises(NotFoundError):
        booking_service.create_booking(make_booking_input(service_id=1))


@freeze_time("2026-06-01 10:00:00")
@pytest.mark.parametrize(
    ("target_date", "start_time"),
    [
        (datetime.date(2026, 5, 31), "10:00"),  # Fecha pasada
        (datetime.date(2026, 6, 1), "09:45"),  # Hora pasada hoy
        (datetime.date(2026, 6, 1), "10:00"),  # Hora exacta actual (<= now)
    ],
)
def test_create_booking_rejects_past_or_current_datetime(
    booking_service: BookingService, target_date: datetime.date, start_time: str
):
    with pytest.raises(BookingError, match="pasadas"):
        booking_service.create_booking(
            make_booking_input(date=target_date, start_time=start_time)
        )


@freeze_time("2026-06-01 09:00:00")
def test_create_booking_rejects_closed_day(booking_service: BookingService):
    with pytest.raises(BookingError, match="cerrada"):
        booking_service.create_booking(
            make_booking_input(date=datetime.date(2026, 6, 7), start_time="10:00")
        )


@freeze_time("2026-06-01 09:00:00")
@pytest.mark.parametrize(
    ("target_date", "service_id", "start_time"),
    [
        (datetime.date(2026, 6, 2), 1, "09:15"),  # Antes de apertura
        (datetime.date(2026, 6, 2), 1, "14:00"),  # Entre turno mañana y tarde
        (datetime.date(2026, 6, 2), 1, "13:15"),  # 30 min supera cierre 13:30
        (datetime.date(2026, 6, 2), 3, "13:00"),  # 45 min supera cierre 13:30
        (datetime.date(2026, 6, 2), 1, "19:45"),  # 30 min supera cierre 20:00
        (datetime.date(2026, 6, 2), 1, "09:40"),  # No alineado a intervalos de 15 min
        (datetime.date(2026, 6, 6), 1, "13:45"),  # Sábado supera cierre 14:00
        (datetime.date(2026, 6, 6), 1, "16:00"),  # Sábado sin turno de tarde
    ],
)
def test_create_booking_rejects_invalid_shift_or_interval(
    booking_service: BookingService,
    target_date: datetime.date,
    service_id: int,
    start_time: str,
):
    with pytest.raises(BookingError):
        booking_service.create_booking(
            make_booking_input(
                date=target_date, service_id=service_id, start_time=start_time
            )
        )


@freeze_time("2026-06-01 09:00:00")
def test_create_booking_overlap_raises_conflict_and_cancelled_slot_can_be_rebooked(
    booking_service: BookingService,
):
    first = booking_service.create_booking(
        make_booking_input(date=datetime.date(2026, 6, 3), start_time="10:00")
    )

    with pytest.raises(ConflictError):
        booking_service.create_booking(
            make_booking_input(date=datetime.date(2026, 6, 3), start_time="10:15")
        )

    booking_service.cancel_booking(first.booking_code)

    rebooked = booking_service.create_booking(
        make_booking_input(date=datetime.date(2026, 6, 3), start_time="10:00")
    )
    assert rebooked.booking_code != first.booking_code
    assert rebooked.status == BookingStatus.CONFIRMED


@freeze_time("2026-06-01 09:00:00")
def test_get_booking_normalizes_code_and_handles_not_found(
    booking_service: BookingService,
):
    created = booking_service.create_booking(make_booking_input())

    found = booking_service.get_booking(f"  {created.booking_code.lower()}  ")
    assert found.booking_code == created.booking_code

    with pytest.raises(NotFoundError):
        booking_service.get_booking("CITA-NOEXST")


# --- Cancelación y valor límite exacto de 24h ---


@pytest.mark.parametrize(
    "cancel_time",
    [
        "2026-06-02 09:59:59",  # 24h 00m 01s antes -> permitido
        "2026-06-02 10:00:00",  # Exactamente 24h 00m 00s antes -> permitido
    ],
)
def test_cancel_booking_allowed_at_or_before_24h_boundary(
    booking_service: BookingService, cancel_time: str
):
    with freeze_time("2026-06-01 09:00:00"):
        booking = booking_service.create_booking(
            make_booking_input(date=datetime.date(2026, 6, 3), start_time="10:00")
        )

    with freeze_time(cancel_time):
        cancelled = booking_service.cancel_booking(booking.booking_code)

    assert cancelled.status == BookingStatus.CANCELLED


@pytest.mark.parametrize(
    "cancel_time",
    [
        "2026-06-02 10:00:01",  # 23h 59m 59s antes -> rechazado
        "2026-06-03 09:59:59",  # 1 segundo antes -> rechazado
        "2026-06-03 10:30:00",  # Cita ya pasada -> rechazado
    ],
)
def test_cancel_booking_rejected_under_24h_boundary(
    booking_service: BookingService, cancel_time: str
):
    with freeze_time("2026-06-01 09:00:00"):
        booking = booking_service.create_booking(
            make_booking_input(date=datetime.date(2026, 6, 3), start_time="10:00")
        )

    with freeze_time(cancel_time):
        with pytest.raises(BookingError, match="24 horas"):
            booking_service.cancel_booking(booking.booking_code)

    assert booking_service.get_booking(booking.booking_code).status == BookingStatus.CONFIRMED


@freeze_time("2026-06-01 09:00:00")
def test_cancel_booking_already_cancelled_and_not_found(
    booking_service: BookingService, monkeypatch: pytest.MonkeyPatch
):
    booking = booking_service.create_booking(
        make_booking_input(date=datetime.date(2026, 6, 3), start_time="10:00")
    )
    booking_service.cancel_booking(booking.booking_code)

    with pytest.raises(BookingError, match="ya estaba cancelada"):
        booking_service.cancel_booking(booking.booking_code)

    with pytest.raises(NotFoundError):
        booking_service.cancel_booking("CITA-NOEXST")

    # Rama defensiva: si la BD devuelve None al actualizar
    booking2 = booking_service.create_booking(
        make_booking_input(date=datetime.date(2026, 6, 3), start_time="11:00")
    )
    monkeypatch.setattr(booking_service.db, "cancel_booking", lambda _: None)
    with pytest.raises(NotFoundError):
        booking_service.cancel_booking(booking2.booking_code)