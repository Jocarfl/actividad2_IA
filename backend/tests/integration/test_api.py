import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time

pytestmark = pytest.mark.integration


def build_booking_payload(**overrides) -> dict:
    payload = {
        "service_id": 1,  # Corte de pelo (30 min)
        "customer_name": "Elena Martínez",
        "customer_phone": "611222333",
        "date": "2026-06-03",  # Miércoles
        "start_time": "10:00",
        "notes": "Pelo corto a los lados",
    }
    payload.update(overrides)
    return payload


# --- Endpoints de catálogo y horarios ---


def test_get_services_returns_200_and_active_catalog(client: TestClient):
    response = client.get("/api/services")

    assert response.status_code == 200
    services = response.json()
    assert len(services) == 3
    assert [s["name"] for s in services] == ["Corte de pelo", "Barba", "Corte + Barba"]
    assert all(s["active"] is True for s in services)


def test_get_working_hours_returns_200_and_full_week(client: TestClient):
    response = client.get("/api/working-hours")

    assert response.status_code == 200
    hours = response.json()
    assert len(hours) == 7
    assert [h["day_of_week"] for h in hours] == [0, 1, 2, 3, 4, 5, 6]
    assert hours[5]["afternoon_open"] is None  # Sábado solo mañana
    assert hours[6]["is_closed"] is True  # Domingo cerrado


# --- Endpoint de disponibilidad ---


@freeze_time("2026-06-01 09:00:00")
def test_get_availability_returns_200_for_open_and_closed_days(client: TestClient):
    open_day = client.get(
        "/api/availability", params={"date": "2026-06-03", "service_id": 1}
    )
    assert open_day.status_code == 200
    data = open_day.json()
    assert data["date"] == "2026-06-03"
    assert data["service_id"] == 1
    assert data["duration_minutes"] == 30
    assert data["available_slots"][0] == "09:30"
    assert data["available_slots"][-1] == "19:30"

    sunday = client.get(
        "/api/availability", params={"date": "2026-06-07", "service_id": 1}
    )
    assert sunday.status_code == 200
    assert sunday.json()["available_slots"] == []


@freeze_time("2026-06-01 09:00:00")
def test_get_availability_returns_404_for_unknown_service(client: TestClient):
    response = client.get(
        "/api/availability", params={"date": "2026-06-03", "service_id": 999}
    )

    assert response.status_code == 404
    body = response.json()
    assert "detail" in body and isinstance(body["detail"], str) and body["detail"]


@pytest.mark.parametrize(
    "params",
    [
        {},  # Faltan ambos parámetros
        {"date": "2026-06-03"},  # Falta service_id
        {"service_id": 1},  # Falta date
        {"date": "fecha-invalida", "service_id": 1},  # Formato de fecha inválido
        {"date": "2026-06-03", "service_id": 0},  # service_id <= 0
    ],
)
def test_get_availability_returns_422_on_invalid_query_params(
    client: TestClient, params: dict
):
    response = client.get("/api/availability", params=params)

    assert response.status_code == 422
    body = response.json()
    assert "detail" in body and isinstance(body["detail"], list) and len(body["detail"]) > 0


# --- Endpoints de reservas y códigos de error HTTP ---


@freeze_time("2026-06-01 09:00:00")
def test_create_booking_returns_201_and_persists_detail(client: TestClient):
    response = client.post("/api/bookings", json=build_booking_payload())

    assert response.status_code == 201
    booking = response.json()
    assert booking["booking_code"].startswith("CITA-")
    assert booking["status"] == "confirmado"
    assert booking["start_time"] == "10:00"
    assert booking["end_time"] == "10:30"
    assert booking["service_name"] == "Corte de pelo"
    assert booking["service_price"] == 14.0
    assert booking["service_duration_minutes"] == 30


@freeze_time("2026-06-01 09:00:00")
@pytest.mark.parametrize(
    "overrides",
    [
        {"customer_name": "Elena123"},  # Nombre con dígitos
        {"customer_name": "   "},  # Nombre en blanco
        {"customer_phone": "611 222 333"},  # Teléfono con espacios
        {"customer_phone": "+34611222333"},  # Teléfono con símbolo
        {"start_time": "25:00"},  # Hora inválida
        {"service_id": 0},  # service_id inválido
        {"date": "2026-02-30"},  # Fecha inexistente
    ],
)
def test_create_booking_returns_422_with_detail_on_validation_error(
    client: TestClient, overrides: dict
):
    response = client.post("/api/bookings", json=build_booking_payload(**overrides))

    assert response.status_code == 422
    body = response.json()
    assert "detail" in body and isinstance(body["detail"], list) and len(body["detail"]) > 0


@freeze_time("2026-06-01 09:00:00")
@pytest.mark.parametrize(
    "overrides",
    [
        {"date": "2026-05-31", "start_time": "10:00"},  # Fecha pasada
        {"date": "2026-06-07", "start_time": "10:00"},  # Domingo cerrado
        {"date": "2026-06-03", "start_time": "14:00"},  # Fuera de turno
        {"date": "2026-06-03", "start_time": "13:15"},  # Supera cierre de mañana
        {"date": "2026-06-03", "start_time": "09:40"},  # Intervalo no múltiplo de 15 min
    ],
)
def test_create_booking_returns_400_with_detail_on_business_rule_error(
    client: TestClient, overrides: dict
):
    response = client.post("/api/bookings", json=build_booking_payload(**overrides))

    assert response.status_code == 400
    body = response.json()
    assert "detail" in body and isinstance(body["detail"], str) and body["detail"]


@freeze_time("2026-06-01 09:00:00")
def test_create_booking_returns_404_with_detail_for_unknown_service(client: TestClient):
    response = client.post("/api/bookings", json=build_booking_payload(service_id=999))

    assert response.status_code == 404
    body = response.json()
    assert "detail" in body and isinstance(body["detail"], str) and body["detail"]


@freeze_time("2026-06-01 09:00:00")
def test_create_booking_returns_409_with_detail_on_overlap(client: TestClient):
    first = client.post("/api/bookings", json=build_booking_payload(start_time="10:00"))
    assert first.status_code == 201

    conflict = client.post(
        "/api/bookings", json=build_booking_payload(start_time="10:15")
    )
    assert conflict.status_code == 409
    body = conflict.json()
    assert "detail" in body and "solapa" in body["detail"].lower()


def test_get_and_cancel_booking_return_404_with_detail_when_not_found(
    client: TestClient,
):
    get_resp = client.get("/api/bookings/CITA-NOEXST")
    assert get_resp.status_code == 404
    assert "detail" in get_resp.json() and get_resp.json()["detail"]

    cancel_resp = client.patch("/api/bookings/CITA-NOEXST/cancel")
    assert cancel_resp.status_code == 404
    assert "detail" in cancel_resp.json() and cancel_resp.json()["detail"]


def test_cancel_booking_returns_400_with_detail_under_24h_and_if_already_cancelled(
    client: TestClient,
):
    with freeze_time("2026-06-01 09:00:00"):
        created = client.post(
            "/api/bookings",
            json=build_booking_payload(date="2026-06-03", start_time="10:00"),
        )
        assert created.status_code == 201
        code = created.json()["booking_code"]

    # Menos de 24h (23h 59m 59s) -> 400 Bad Request
    with freeze_time("2026-06-02 10:00:01"):
        too_late = client.patch(f"/api/bookings/{code}/cancel")
        assert too_late.status_code == 400
        assert "detail" in too_late.json() and "24 horas" in too_late.json()["detail"]

    # Con >= 24h -> 200 OK; segundo intento -> 400 Bad Request
    with freeze_time("2026-06-02 10:00:00"):
        cancelled = client.patch(f"/api/bookings/{code}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelado"

        again = client.patch(f"/api/bookings/{code}/cancel")
        assert again.status_code == 400
        assert "detail" in again.json() and "ya estaba cancelada" in again.json()["detail"].lower()


# --- Flujo completo de usuario (End-to-End a nivel API) ---


@freeze_time("2026-06-01 09:00:00")
def test_full_user_booking_lifecycle(client: TestClient):
    # 1. El cliente consulta servicios y horario semanal
    services_resp = client.get("/api/services")
    assert services_resp.status_code == 200
    service_id = services_resp.json()[0]["id"]  # Corte de pelo (30 min)

    hours_resp = client.get("/api/working-hours")
    assert hours_resp.status_code == 200
    assert hours_resp.json()[2]["is_closed"] is False  # Miércoles abierto

    # 2. Consulta disponibilidad para el miércoles 2026-06-03
    avail_before = client.get(
        "/api/availability", params={"date": "2026-06-03", "service_id": service_id}
    )
    assert avail_before.status_code == 200
    assert "10:00" in avail_before.json()["available_slots"]

    # 3. Crea una reserva a las 10:00
    create_resp = client.post(
        "/api/bookings",
        json=build_booking_payload(
            service_id=service_id, date="2026-06-03", start_time="10:00"
        ),
    )
    assert create_resp.status_code == 201
    booking_code = create_resp.json()["booking_code"]

    # 4. Comprueba que 09:45, 10:00 y 10:15 han desaparecido de la disponibilidad
    avail_booked = client.get(
        "/api/availability", params={"date": "2026-06-03", "service_id": service_id}
    )
    assert avail_booked.status_code == 200
    slots_booked = avail_booked.json()["available_slots"]
    assert "09:45" not in slots_booked
    assert "10:00" not in slots_booked
    assert "10:15" not in slots_booked
    assert "10:30" in slots_booked

    # 5. Consulta su reserva con el código en minúsculas (normalización)
    lookup_resp = client.get(f"/api/bookings/{booking_code.lower()}")
    assert lookup_resp.status_code == 200
    assert lookup_resp.json()["booking_code"] == booking_code
    assert lookup_resp.json()["status"] == "confirmado"

    # 6. Cancela la reserva con más de 24h de antelación
    cancel_resp = client.patch(f"/api/bookings/{booking_code}/cancel")
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelado"

    # 7. Verifica que el estado persistido es 'cancelado' y el hueco vuelve a estar libre
    lookup_after = client.get(f"/api/bookings/{booking_code}")
    assert lookup_after.status_code == 200
    assert lookup_after.json()["status"] == "cancelado"

    avail_released = client.get(
        "/api/availability", params={"date": "2026-06-03", "service_id": service_id}
    )
    assert avail_released.status_code == 200
    assert "10:00" in avail_released.json()["available_slots"]

    # 8. Otro cliente puede reservar ese mismo hueco liberado
    rebook_resp = client.post(
        "/api/bookings",
        json=build_booking_payload(
            service_id=service_id,
            customer_name="David López",
            customer_phone="699888777",
            date="2026-06-03",
            start_time="10:00",
        ),
    )
    assert rebook_resp.status_code == 201
    assert rebook_resp.json()["booking_code"] != booking_code


# --- Cabeceras CORS ---


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
def test_cors_allows_configured_frontend_origins(client: TestClient, origin: str):
    # Petición simple GET
    simple_resp = client.get("/api/services", headers={"Origin": origin})
    assert simple_resp.status_code == 200
    assert simple_resp.headers.get("access-control-allow-origin") == origin
    assert simple_resp.headers.get("access-control-allow-credentials") == "true"

    # Petición preflight OPTIONS (por ejemplo para POST /api/bookings con JSON)
    preflight_resp = client.options(
        "/api/bookings",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight_resp.status_code == 200
    assert preflight_resp.headers.get("access-control-allow-origin") == origin
    assert preflight_resp.headers.get("access-control-allow-credentials") == "true"
    assert "POST" in preflight_resp.headers.get("access-control-allow-methods", "")
    assert "content-type" in preflight_resp.headers.get(
        "access-control-allow-headers", ""
    ).lower()


def test_cors_blocks_unconfigured_origin(client: TestClient):
    disallowed_origin = "http://malicious-site.example.com"

    simple_resp = client.get("/api/services", headers={"Origin": disallowed_origin})
    assert simple_resp.status_code == 200
    assert "access-control-allow-origin" not in simple_resp.headers

    preflight_resp = client.options(
        "/api/bookings",
        headers={
            "Origin": disallowed_origin,
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight_resp.status_code == 400
    assert "access-control-allow-origin" not in preflight_resp.headers