import datetime
import re

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e


def next_sunday_iso() -> str:
    """Devuelve el próximo domingo estrictamente futuro (YYYY-MM-DD)."""
    today = datetime.date.today()
    days_ahead = (6 - today.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    return (today + datetime.timedelta(days=days_ahead)).isoformat()


def next_open_weekday_iso(min_days_ahead: int = 3) -> str:
    """Devuelve un día laborable (L-V) al menos min_days_ahead días en el futuro (>24h)."""
    candidate = datetime.date.today() + datetime.timedelta(days=min_days_ahead)
    while candidate.weekday() >= 5:  # Saltar sábado (5) y domingo (6)
        candidate += datetime.timedelta(days=1)
    return candidate.isoformat()


def select_booking_date(page: Page, date_iso: str) -> None:
    """Rellena la fecha y espera a que el backend devuelva la disponibilidad para ese día."""
    with page.expect_response(
        lambda resp: "/api/availability" in resp.url
        and f"date={date_iso}" in resp.url
        and resp.status == 200
    ):
        page.get_by_label("Fecha").fill(date_iso)


def test_catalog_working_hours_and_service_preselection(
    page: Page, frontend_url: str
):
    page.goto(frontend_url)

    # 1. Comprobar que cargan los 3 servicios con precio y duración
    service_cards = page.locator(".service-item")
    expect(service_cards).to_have_count(3)

    expected_services = [
        ("Corte de pelo", "14 €", "30 min"),
        ("Barba", "10 €", "20 min"),
        ("Corte + Barba", "22 €", "45 min"),
    ]
    for index, (name, price, duration) in enumerate(expected_services):
        card = service_cards.nth(index)
        expect(card.locator("h3")).to_have_text(name)
        expect(card.locator(".price")).to_have_text(price)
        expect(card.locator(".duration")).to_have_text(duration)

    # 2. Comprobar que cargan los 7 días de la semana y domingo figura cerrado
    hours_rows = page.locator(".hours-row")
    expect(hours_rows).to_have_count(7)
    for index, day_name in enumerate(
        ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    ):
        expect(hours_rows.nth(index)).to_contain_text(day_name)

    expect(hours_rows.nth(6)).to_contain_text("Cerrado")
    expect(page.locator(".today-tag")).to_have_count(1)

    # 3. Pulsar "Reservar" en "Barba" (id=2, distinto al valor por defecto)
    service_cards.nth(1).get_by_role("button", name="Reservar").click()

    expect(page.locator("button.tab-active")).to_have_text("Reservar cita")
    expect(page.get_by_role("heading", name="Reservar cita")).to_be_visible()
    expect(page.get_by_label("Servicio")).to_have_value("2")


def test_closed_sunday_shows_no_slots_and_disables_confirm(
    page: Page, frontend_url: str
):
    page.goto(frontend_url)
    page.get_by_role("button", name="Reservar cita").click()

    select_booking_date(page, next_sunday_iso())

    expect(
        page.get_by_text("No hay horas disponibles para este día")
    ).to_be_visible()
    expect(page.locator(".slot-btn")).to_have_count(0)
    expect(page.get_by_role("button", name="Confirmar reserva")).to_be_disabled()


def test_validation_error_then_successful_booking(page: Page, frontend_url: str):
    page.goto(frontend_url)
    page.get_by_role("button", name="Reservar cita").click()

    workday = next_open_weekday_iso(min_days_ahead=3)
    select_booking_date(page, workday)

    slot_btn = page.get_by_role("button", name="10:00", exact=True)
    expect(slot_btn).to_be_visible()
    slot_btn.click()

    # Intento con teléfono inválido (contiene espacios)
    page.get_by_label("Nombre completo").fill("Lucía Fernández")
    page.get_by_label("Teléfono (solo números)").fill("612 345 678")
    page.get_by_role("button", name="Confirmar reserva").click()

    error_alert = page.locator(".alert-error")
    expect(error_alert).to_be_visible()
    expect(error_alert).to_contain_text("solo números")

    # Corregir teléfono y confirmar reserva
    page.get_by_label("Teléfono (solo números)").fill("612345678")
    page.get_by_label("Notas (opcional)").fill("Corte clásico")
    page.get_by_role("button", name="Confirmar reserva").click()

    expect(page.get_by_role("heading", name="Cita confirmada")).to_be_visible()
    code_locator = page.locator(".booking-code")
    expect(code_locator).to_be_visible()
    expect(code_locator).to_have_text(re.compile(r"^CITA-[A-Z2-9]{6}$"))
    expect(page.locator(".confirmation-card")).to_contain_text("Lucía Fernández")
    expect(page.locator(".confirmation-card")).to_contain_text("612345678")


def test_lookup_and_cancel_booking_in_my_reservation(
    page: Page, frontend_url: str
):
    page.goto(frontend_url)

    # 1. Crear primero una reserva en un día laborable futuro (>24h) para aislar el test
    page.get_by_role("button", name="Reservar cita").click()
    workday = next_open_weekday_iso(min_days_ahead=3)
    select_booking_date(page, workday)

    slot_btn = page.get_by_role("button", name="11:00", exact=True)
    expect(slot_btn).to_be_visible()
    slot_btn.click()

    page.get_by_label("Nombre completo").fill("Javier Navarro")
    page.get_by_label("Teléfono (solo números)").fill("699111222")
    page.get_by_role("button", name="Confirmar reserva").click()

    code_locator = page.locator(".booking-code")
    expect(code_locator).to_be_visible()
    booking_code = code_locator.inner_text().strip()

    # 2. Ir a "Mi reserva" y buscar por el código generado
    page.get_by_role("button", name="Mi reserva").click()
    page.get_by_placeholder("Código de reserva (CITA-XXXXXX)").fill(booking_code)
    page.get_by_role("button", name="Buscar").click()

    expect(page.locator(".booking-code")).to_have_text(booking_code)
    expect(page.locator(".status-badge")).to_have_text("Confirmada")

    # 3. Aceptar el diálogo window.confirm() al pulsar "Cancelar cita"
    dialog_messages: list[str] = []

    def accept_dialog(dialog) -> None:
        dialog_messages.append(dialog.message)
        dialog.accept()

    page.once("dialog", accept_dialog)
    page.get_by_role("button", name="Cancelar cita").click()

    # 4. Verificar cambio de estado a Cancelada
    expect(page.locator(".status-badge")).to_have_text("Cancelada")
    expect(page.locator(".alert-success")).to_contain_text("cancelada correctamente")
    expect(page.get_by_role("button", name="Cancelar cita")).to_be_hidden()
    assert any(booking_code in msg for msg in dialog_messages)