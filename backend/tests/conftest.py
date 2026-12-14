from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.booking_service import BookingService
from app.database import Database


@pytest.fixture
def test_db(tmp_path: Path) -> Database:
    """Crea una base de datos SQLite temporal e inicializada, aislada para cada test."""
    db_file = tmp_path / "test_peluqueria.db"
    db = Database(db_path=db_file)
    db.init_db()
    return db


@pytest.fixture
def booking_service(test_db: Database) -> BookingService:
    """Devuelve un BookingService conectado exclusivamente a la BD temporal."""
    return BookingService(test_db)


@pytest.fixture
def client(
    test_db: Database,
    booking_service: BookingService,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    """Cliente de pruebas FastAPI aislado de la base de datos de producción."""
    monkeypatch.setattr(main_module, "db", test_db)
    monkeypatch.setattr(main_module, "booking_service", booking_service)

    with TestClient(main_module.app) as test_client:
        yield test_client