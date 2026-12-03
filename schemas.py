"""Request and response shapes used by the SeatDesk API."""

from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: str


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: str


class TripRead(BaseModel):
    id: int
    origin: str
    destination: str
    operator: str
    departure_at: str
    bus_type: str
    fare_inr: int
    seats_left: int


class TripPage(BaseModel):
    items: list[TripRead]
    total: int
    page: int
    limit: int


class BookingCreate(BaseModel):
    trip_id: int
    seats: int = Field(ge=1, le=6)


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trip_id: int
    passenger_id: int
    seats: int
    amount_inr: int
    status: str
    created_at: str


class BookingPage(BaseModel):
    items: list[BookingRead]
    total: int
    page: int
    limit: int


class BookingStatusUpdate(BaseModel):
    status: str


class CancellationRead(BaseModel):
    id: int
    status: str
    refund_inr: int


class ReleaseHoldsRead(BaseModel):
    released: int
    booking_ids: list[int]


class TripSearchRequest(BaseModel):
    query: str


class TripSearchResponse(BaseModel):
    parsed: dict[str, str | int | None]
    total: int
    trips: list[TripRead]


class AdvisoryRead(BaseModel):
    id: int
    title: str
    score: float


class TimetableTripRead(BaseModel):
    trip_id: int
    operator: str
    departure_at: str
