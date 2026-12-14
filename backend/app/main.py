import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.booking_service import (
    BookingError,
    BookingService,
    ConflictError,
    NotFoundError,
)
from app.database import Database
from app.models import (
    AvailabilityResponse,
    BookingCreate,
    BookingDetail,
    Service,
    WorkingHours,
)

db = Database()
booking_service = BookingService(db)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    yield


app = FastAPI(
    title="API Peluquería",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(NotFoundError)
async def not_found_handler(_: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(ConflictError)
async def conflict_handler(_: Request, exc: ConflictError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(BookingError)
async def booking_error_handler(_: Request, exc: BookingError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/api/services", response_model=list[Service])
def get_services() -> list[Service]:
    return booking_service.list_services()


@app.get("/api/working-hours", response_model=list[WorkingHours])
def get_working_hours() -> list[WorkingHours]:
    return booking_service.list_working_hours()


@app.get("/api/availability", response_model=AvailabilityResponse)
def get_availability(
    date: datetime.date = Query(..., description="Fecha en formato YYYY-MM-DD"),
    service_id: int = Query(..., gt=0, description="ID del servicio"),
) -> AvailabilityResponse:
    return booking_service.get_available_slots(date, service_id)


@app.post(
    "/api/bookings",
    response_model=BookingDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_booking(payload: BookingCreate) -> BookingDetail:
    return booking_service.create_booking(payload)


@app.get("/api/bookings/{booking_code}", response_model=BookingDetail)
def get_booking(booking_code: str) -> BookingDetail:
    return booking_service.get_booking(booking_code)


@app.patch("/api/bookings/{booking_code}/cancel", response_model=BookingDetail)
def cancel_booking(booking_code: str) -> BookingDetail:
    return booking_service.cancel_booking(booking_code)