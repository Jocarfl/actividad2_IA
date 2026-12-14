import sqlite3
from pathlib import Path

import pytest

from app.database import Database
from app.models import BookingStatus

pytestmark = pytest.mark.unit


def insert_booking(db: Database, **overrides):
    data = {
        "booking_code": "CITA-AAA111",
        "service_id": 1,
        "customer_name": "Laura Gómez",
        "customer_phone": "600111222",
        "date_str": "2026-06-02",
        "start_time": "10:00",
        "end_time": "10:30",
        "notes": None,
    }
    data.update(overrides)
    return db.create_booking(**data)


def test_init_db_creates_tables_and_seeds_initial_data(tmp_path: Path):
    db = Database(db_path=tmp_path / "fresh.db")
    db.init_db()

    with db.get_connection() as conn:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }

    assert {"services", "working_hours", "bookings"}.issubset(tables)
    assert len(db.get_active_services()) == 3
    assert len(db.get_working_hours()) == 7


def test_init_db_is_idempotent(test_db: Database):
    test_db.init_db()
    test_db.init_db()

    services = test_db.get_active_services()
    hours = test_db.get_working_hours()

    assert [s.name for s in services] == ["Corte de pelo", "Barba", "Corte + Barba"]
    assert len(hours) == 7


def test_get_active_services_excludes_inactive_and_get_by_id(test_db: Database):
    with test_db.get_connection() as conn:
        conn.execute("UPDATE services SET active = 0 WHERE id = 2")

    active_ids = [s.id for s in test_db.get_active_services()]
    assert active_ids == [1, 3]

    inactive = test_db.get_service_by_id(2)
    assert inactive is not None
    assert inactive.active is False
    assert test_db.get_service_by_id(999) is None


def test_working_hours_queries(test_db: Database):
    hours = test_db.get_working_hours()
    assert [h.day_of_week for h in hours] == [0, 1, 2, 3, 4, 5, 6]

    monday = test_db.get_working_hours_by_day(0)
    saturday = test_db.get_working_hours_by_day(5)
    sunday = test_db.get_working_hours_by_day(6)

    assert monday is not None and monday.morning_open == "09:30" and monday.afternoon_close == "20:00"
    assert saturday is not None and saturday.morning_close == "14:00" and saturday.afternoon_open is None
    assert sunday is not None and sunday.is_closed is True
    assert test_db.get_working_hours_by_day(99) is None


def test_create_and_query_booking(test_db: Database):
    created = insert_booking(test_db, notes="Primera visita")

    assert created is not None
    assert created.booking_code == "CITA-AAA111"
    assert created.status == BookingStatus.CONFIRMED
    assert created.service_name == "Corte de pelo"
    assert created.service_price == 14.0
    assert created.service_duration_minutes == 30
    assert created.notes == "Primera visita"
    assert created.created_at

    assert test_db.booking_code_exists("CITA-AAA111") is True
    assert test_db.booking_code_exists("CITA-NOEXST") is False

    fetched = test_db.get_booking_by_code("CITA-AAA111")
    assert fetched is not None
    assert fetched.id == created.id
    assert test_db.get_booking_by_code("CITA-NOEXST") is None


@pytest.mark.parametrize(
    ("start_time", "end_time"),
    [
        ("10:00", "10:30"),  # Exactamente la misma franja
        ("09:45", "10:15"),  # Solape parcial al inicio
        ("10:15", "10:45"),  # Solape parcial al final
        ("10:05", "10:25"),  # Contenida dentro de la existente
        ("09:45", "10:45"),  # Envuelve completamente a la existente
    ],
)
def test_create_booking_rejects_overlapping_confirmed_bookings(
    test_db: Database, start_time: str, end_time: str
):
    assert insert_booking(test_db, booking_code="CITA-BASE01") is not None

    overlapping = insert_booking(
        test_db,
        booking_code="CITA-OVER01",
        start_time=start_time,
        end_time=end_time,
    )

    assert overlapping is None
    assert test_db.booking_code_exists("CITA-OVER01") is False


def test_create_booking_allows_adjacent_slots_and_other_dates(test_db: Database):
    assert insert_booking(test_db, booking_code="CITA-MID001", start_time="10:00", end_time="10:30") is not None

    before = insert_booking(test_db, booking_code="CITA-BEF001", start_time="09:30", end_time="10:00")
    after = insert_booking(test_db, booking_code="CITA-AFT001", start_time="10:30", end_time="11:00")
    other_day = insert_booking(
        test_db,
        booking_code="CITA-DAY002",
        date_str="2026-06-03",
        start_time="10:00",
        end_time="10:30",
    )

    assert before is not None
    assert after is not None
    assert other_day is not None


def test_create_booking_allows_slot_freed_by_cancelled_booking(test_db: Database):
    assert insert_booking(test_db, booking_code="CITA-OLD001") is not None
    cancelled = test_db.cancel_booking("CITA-OLD001")
    assert cancelled is not None and cancelled.status == BookingStatus.CANCELLED

    replacement = insert_booking(test_db, booking_code="CITA-NEW001")
    assert replacement is not None
    assert replacement.status == BookingStatus.CONFIRMED


def test_get_confirmed_bookings_by_date_filters_and_orders(test_db: Database):
    insert_booking(test_db, booking_code="CITA-LATE01", start_time="12:00", end_time="12:30")
    insert_booking(test_db, booking_code="CITA-EARL01", start_time="09:30", end_time="10:00")
    insert_booking(test_db, booking_code="CITA-CANC01", start_time="11:00", end_time="11:30")
    insert_booking(
        test_db,
        booking_code="CITA-OTHR01",
        date_str="2026-06-03",
        start_time="10:00",
        end_time="10:30",
    )
    test_db.cancel_booking("CITA-CANC01")

    confirmed = test_db.get_confirmed_bookings_by_date("2026-06-02")
    assert [b.booking_code for b in confirmed] == ["CITA-EARL01", "CITA-LATE01"]


def test_cancel_booking_nonexistent_returns_none(test_db: Database):
    assert test_db.cancel_booking("CITA-NOEXST") is None


def test_create_booking_rolls_back_on_integrity_errors(test_db: Database):
    assert insert_booking(test_db, booking_code="CITA-DUP001", start_time="10:00", end_time="10:30") is not None

    # Código de reserva duplicado en otra franja -> IntegrityError y rollback limpio
    with pytest.raises(sqlite3.IntegrityError):
        insert_booking(test_db, booking_code="CITA-DUP001", start_time="11:00", end_time="11:30")

    # Clave foránea inválida (PRAGMA foreign_keys = ON) -> IntegrityError
    with pytest.raises(sqlite3.IntegrityError):
        insert_booking(
            test_db,
            booking_code="CITA-BADFK1",
            service_id=999,
            start_time="11:00",
            end_time="11:30",
        )

    confirmed = test_db.get_confirmed_bookings_by_date("2026-06-02")
    assert len(confirmed) == 1