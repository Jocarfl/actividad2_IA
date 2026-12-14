import datetime
import re
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class BookingStatus(str, Enum):
    CONFIRMED = "confirmado"
    CANCELLED = "cancelado"


class Service(BaseModel):
    id: int
    name: str
    description: str = ""
    price: float = Field(..., ge=0)
    duration_minutes: int = Field(..., gt=0)
    active: bool = True


class WorkingHours(BaseModel):
    id: int
    day_of_week: int = Field(..., ge=0, le=6)  # 0=Lunes ... 6=Domingo
    morning_open: Optional[str] = None         # Formato "HH:MM"
    morning_close: Optional[str] = None
    afternoon_open: Optional[str] = None
    afternoon_close: Optional[str] = None
    is_closed: bool = False


class BookingCreate(BaseModel):
    service_id: int = Field(..., gt=0)
    customer_name: str = Field(..., max_length=100)
    customer_phone: str = Field(..., max_length=20)
    date: datetime.date
    start_time: str = Field(..., pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    notes: Optional[str] = Field(default=None, max_length=300)

    @field_validator("customer_name")
    @classmethod
    def validate_customer_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError(
                "El nombre debe tener al menos 2 letras y no puede estar en blanco."
            )
        if not all(ch.isalpha() or ch == " " for ch in cleaned):
            raise ValueError("El nombre solo puede contener letras y espacios.")
        return cleaned

    @field_validator("customer_phone")
    @classmethod
    def validate_customer_phone(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9]{6,20}", value):
            raise ValueError(
                "El teléfono debe contener solo números (sin espacios) y entre 6 y 20 dígitos."
            )
        return value


class Booking(BaseModel):
    id: int
    booking_code: str
    service_id: int
    customer_name: str
    customer_phone: str
    date: datetime.date
    start_time: str
    end_time: str
    status: BookingStatus
    notes: Optional[str] = None
    created_at: str


class BookingDetail(Booking):
    service_name: str
    service_price: float
    service_duration_minutes: int


class AvailabilityResponse(BaseModel):
    date: datetime.date
    service_id: int
    duration_minutes: int
    available_slots: list[str]