import datetime
import secrets

from app.database import Database
from app.models import (
    AvailabilityResponse,
    BookingCreate,
    BookingDetail,
    BookingStatus,
    Service,
    WorkingHours,
)

SLOT_INTERVAL_MINUTES = 15
MIN_CANCEL_HOURS = 24
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class BookingError(Exception):
    """Error de validación o regla de negocio (HTTP 400)."""


class NotFoundError(Exception):
    """Recurso no encontrado (HTTP 404)."""


class ConflictError(Exception):
    """Conflicto por solapamiento de cita confirmada (HTTP 409)."""


class BookingService:
    def __init__(
        self,
        db: Database,
        slot_interval_minutes: int = SLOT_INTERVAL_MINUTES,
    ) -> None:
        self.db = db
        self.slot_interval_minutes = slot_interval_minutes

    # --- Utilidades de tiempo ---

    @staticmethod
    def _to_minutes(hhmm: str) -> int:
        hours, minutes = map(int, hhmm.split(":"))
        return hours * 60 + minutes

    @staticmethod
    def _from_minutes(total_minutes: int) -> str:
        hours, minutes = divmod(total_minutes, 60)
        return f"{hours:02d}:{minutes:02d}"

    @classmethod
    def _shifts_for_day(cls, wh: WorkingHours) -> list[tuple[int, int]]:
        if wh.is_closed:
            return []
        shifts: list[tuple[int, int]] = []
        if wh.morning_open and wh.morning_close:
            shifts.append((cls._to_minutes(wh.morning_open), cls._to_minutes(wh.morning_close)))
        if wh.afternoon_open and wh.afternoon_close:
            shifts.append((cls._to_minutes(wh.afternoon_open), cls._to_minutes(wh.afternoon_close)))
        return shifts

    def _generate_unique_code(self) -> str:
        for _ in range(10):
            suffix = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
            code = f"CITA-{suffix}"
            if not self.db.booking_code_exists(code):
                return code
        raise RuntimeError("No se pudo generar un código de reserva único.")

    # --- Consultas públicas ---

    def list_services(self) -> list[Service]:
        return self.db.get_active_services()

    def list_working_hours(self) -> list[WorkingHours]:
        return self.db.get_working_hours()

    def get_available_slots(
        self, target_date: datetime.date, service_id: int
    ) -> AvailabilityResponse:
        service = self.db.get_service_by_id(service_id)
        if not service or not service.active:
            raise NotFoundError("El servicio solicitado no existe o no está activo.")

        now = datetime.datetime.now()
        if target_date < now.date():
            return AvailabilityResponse(
                date=target_date,
                service_id=service.id,
                duration_minutes=service.duration_minutes,
                available_slots=[],
            )

        wh = self.db.get_working_hours_by_day(target_date.weekday())
        if not wh or wh.is_closed:
            return AvailabilityResponse(
                date=target_date,
                service_id=service.id,
                duration_minutes=service.duration_minutes,
                available_slots=[],
            )

        confirmed = self.db.get_confirmed_bookings_by_date(target_date.isoformat())
        busy_ranges = [
            (self._to_minutes(b.start_time), self._to_minutes(b.end_time))
            for b in confirmed
        ]

        available_slots: list[str] = []
        for shift_start, shift_end in self._shifts_for_day(wh):
            slot_start = shift_start
            while slot_start + service.duration_minutes <= shift_end:
                slot_end = slot_start + service.duration_minutes

                # No mostrar horas pasadas en el día actual
                if target_date == now.date():
                    slot_dt = datetime.datetime.combine(
                        target_date,
                        datetime.time(slot_start // 60, slot_start % 60),
                    )
                    if slot_dt <= now:
                        slot_start += self.slot_interval_minutes
                        continue

                overlaps = any(
                    slot_start < busy_end and slot_end > busy_start
                    for busy_start, busy_end in busy_ranges
                )
                if not overlaps:
                    available_slots.append(self._from_minutes(slot_start))

                slot_start += self.slot_interval_minutes

        return AvailabilityResponse(
            date=target_date,
            service_id=service.id,
            duration_minutes=service.duration_minutes,
            available_slots=available_slots,
        )

    # --- Gestión de reservas ---

    def create_booking(self, data: BookingCreate) -> BookingDetail:
        service = self.db.get_service_by_id(data.service_id)
        if not service or not service.active:
            raise NotFoundError("El servicio seleccionado no existe o no está activo.")

        start_min = self._to_minutes(data.start_time)
        end_min = start_min + service.duration_minutes

        # Regla: no permitir fechas u horas pasadas
        booking_dt = datetime.datetime.combine(
            data.date,
            datetime.time(start_min // 60, start_min % 60),
        )
        if booking_dt <= datetime.datetime.now():
            raise BookingError("No se pueden reservar citas en fechas u horas pasadas.")

        # Comprobar horario de apertura y encaje dentro de un turno
        wh = self.db.get_working_hours_by_day(data.date.weekday())
        if not wh or wh.is_closed:
            raise BookingError("La peluquería está cerrada en la fecha seleccionada.")

        fits_shift = any(
            shift_start <= start_min
            and end_min <= shift_end
            and (start_min - shift_start) % self.slot_interval_minutes == 0
            for shift_start, shift_end in self._shifts_for_day(wh)
        )
        if not fits_shift:
            raise BookingError(
                "La hora elegida no está disponible o el servicio supera el horario de cierre."
            )

        booking_code = self._generate_unique_code()
        created = self.db.create_booking(
            booking_code=booking_code,
            service_id=service.id,
            customer_name=data.customer_name.strip(),
            customer_phone=data.customer_phone.strip(),
            date_str=data.date.isoformat(),
            start_time=data.start_time,
            end_time=self._from_minutes(end_min),
            notes=data.notes.strip() if data.notes else None,
        )
        if not created:
            raise ConflictError(
                "Ya existe una cita confirmada que se solapa con ese horario."
            )
        return created

    def get_booking(self, booking_code: str) -> BookingDetail:
        code = booking_code.strip().upper()
        booking = self.db.get_booking_by_code(code)
        if not booking:
            raise NotFoundError("No se encontró ninguna reserva con ese código.")
        return booking

    def cancel_booking(self, booking_code: str) -> BookingDetail:
        booking = self.get_booking(booking_code)

        if booking.status == BookingStatus.CANCELLED:
            raise BookingError("La reserva ya estaba cancelada.")

        # Regla: permitir cancelar hasta 24 horas antes; rechazar si faltan < 24h
        booking_dt = datetime.datetime.combine(
            booking.date,
            datetime.time.fromisoformat(booking.start_time),
        )
        if booking_dt - datetime.datetime.now() < datetime.timedelta(hours=MIN_CANCEL_HOURS):
            raise BookingError(
                "No se puede cancelar una cita cuando faltan menos de 24 horas para su inicio."
            )

        updated = self.db.cancel_booking(booking.booking_code)
        if not updated:
            raise NotFoundError("No se encontró ninguna reserva con ese código.")
        return updated