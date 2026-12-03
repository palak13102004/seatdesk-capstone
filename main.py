"""FastAPI application for SeatDesk's secured booking workflow."""

import logging
import time
from datetime import datetime, timedelta

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from advisories import ADVISORIES
from algo import cosine_similarity, merge_sorted
from db import Base, engine, get_db
from llm_client import TripQuery, extract_trip_query
from mock_llm import mock_embed
from models import Booking, Ledger, Route, Trip, User
from schemas import (
    AdvisoryRead,
    BookingCreate,
    BookingPage,
    BookingRead,
    BookingStatusUpdate,
    CancellationRead,
    LoginRequest,
    RegisterRequest,
    ReleaseHoldsRead,
    TokenResponse,
    TripPage,
    TripRead,
    TripSearchRequest,
    TripSearchResponse,
    TimetableTripRead,
    UserRead,
)
from security import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from seed_data import DESK_NOW, FMT

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("seatdesk")
app = FastAPI(title="SeatDesk API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def measure_request(request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - started
    response.headers["X-Process-Time"] = f"{elapsed:.6f}"
    logger.info("%s %s %s %.6fs", request.method, request.url.path,
                response.status_code, elapsed)
    return response


@app.on_event("startup")
def create_tables():
    Base.metadata.create_all(bind=engine)


def hours_until(departure_at: str, now: str) -> float:
    return (datetime.strptime(departure_at, FMT) - datetime.strptime(now, FMT)).total_seconds() / 3600


def seats_left(db: Session, trip: Trip) -> int:
    used = db.scalar(
        select(func.coalesce(func.sum(Booking.seats), 0)).where(
            Booking.trip_id == trip.id,
            Booking.status.in_(("held", "confirmed", "boarded", "completed")),
        )
    )
    return trip.total_seats - int(used or 0)


def trip_view(db: Session, trip: Trip, route: Route | None = None) -> dict:
    route = route or db.get(Route, trip.route_id)
    return {
        "id": trip.id,
        "origin": route.origin,
        "destination": route.destination,
        "operator": trip.operator,
        "departure_at": trip.departure_at,
        "bus_type": trip.bus_type,
        "fare_inr": trip.fare_inr,
        "seats_left": seats_left(db, trip),
    }


def matching_trips(db: Session, parsed: TripQuery) -> list[dict]:
    statement = (
        select(Trip, Route)
        .join(Route, Trip.route_id == Route.id)
        .where(Trip.departure_at >= DESK_NOW)
    )
    if parsed.origin:
        statement = statement.where(func.lower(Route.origin) == parsed.origin.lower())
    if parsed.destination:
        statement = statement.where(func.lower(Route.destination) == parsed.destination.lower())
    if parsed.bus_type:
        statement = statement.where(func.lower(Trip.bus_type) == parsed.bus_type.lower())
    if parsed.max_fare_inr is not None:
        statement = statement.where(Trip.fare_inr <= parsed.max_fare_inr)
    rows = db.execute(statement.order_by(Trip.id)).all()
    return [trip_view(db, trip, route) for trip, route in rows]


def append_booking_notification(booking_id: int) -> None:
    with open("notifications.log", "a", encoding="utf-8") as log_file:
        log_file.write(f"booking {booking_id}: held\n")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/register", response_model=TokenResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if len(payload.password.encode("utf-8")) < 8 or len(payload.password.encode("utf-8")) > 72:
        raise HTTPException(status_code=422, detail="Password must be 8 to 72 bytes")
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    user = User(email=payload.email, password_hash=hash_password(payload.password),
                full_name=payload.full_name, role="passenger")
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user), "token_type": "bearer"}


@app.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Wrong email or password")
    return {"access_token": create_access_token(user), "token_type": "bearer"}


@app.get("/auth/me", response_model=UserRead)
def who_am_i(user: User = Depends(get_current_user)):
    return user


@app.get("/trips", response_model=TripPage)
def list_trips(
    origin: str | None = None,
    destination: str | None = None,
    bus_type: str | None = None,
    max_fare: int | None = Query(default=None, gt=0),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    statement = select(Trip, Route).join(Route, Trip.route_id == Route.id).where(Trip.departure_at >= DESK_NOW)
    if origin:
        statement = statement.where(func.lower(Route.origin) == origin.lower())
    if destination:
        statement = statement.where(func.lower(Route.destination) == destination.lower())
    if bus_type:
        statement = statement.where(func.lower(Trip.bus_type) == bus_type.lower())
    if max_fare is not None:
        statement = statement.where(Trip.fare_inr <= max_fare)
    rows = db.execute(statement.order_by(Trip.id)).all()
    total = len(rows)
    page_rows = rows[(page - 1) * limit: page * limit]
    return {"items": [trip_view(db, trip, route) for trip, route in page_rows],
            "total": total, "page": page, "limit": limit}


@app.get("/trips/{trip_id}", response_model=TripRead)
def get_trip(trip_id: int, db: Session = Depends(get_db)):
    trip = db.get(Trip, trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="Unknown trip")
    return trip_view(db, trip)


@app.post("/bookings", response_model=BookingRead, status_code=201)
def create_booking(
    payload: BookingCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("passenger")),
):
    trip = db.get(Trip, payload.trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="Unknown trip")
    if trip.departure_at < DESK_NOW:
        raise HTTPException(status_code=400, detail="This trip has already departed")
    remaining = seats_left(db, trip)
    if payload.seats > remaining:
        raise HTTPException(status_code=400, detail=f"Only {remaining} seats are left")
    booking = Booking(trip_id=trip.id, passenger_id=user.id, seats=payload.seats,
                      amount_inr=payload.seats * trip.fare_inr, status="held", created_at=DESK_NOW)
    db.add(booking)
    db.commit()
    db.refresh(booking)
    background_tasks.add_task(append_booking_notification, booking.id)
    return booking


@app.get("/bookings", response_model=BookingPage)
def list_bookings(
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role == "conductor":
        raise HTTPException(status_code=403, detail="Not enough permissions")
    statement = select(Booking)
    if user.role == "passenger":
        statement = statement.where(Booking.passenger_id == user.id)
    if status:
        statement = statement.where(Booking.status == status)
    rows = list(db.scalars(statement.order_by(Booking.id)).all())
    total = len(rows)
    return {"items": rows[(page - 1) * limit: page * limit],
            "total": total, "page": page, "limit": limit}


@app.post("/bookings/{booking_id}/pay", response_model=BookingRead)
def pay_booking(
    booking_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("passenger")),
):
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Unknown booking")
    if booking.passenger_id != user.id:
        raise HTTPException(status_code=403, detail="Not your booking")
    if booking.status != "held":
        raise HTTPException(status_code=400, detail="Booking is not held")
    booking.status = "confirmed"
    db.add(Ledger(booking_id=booking.id, entry_type="charge", amount_inr=booking.amount_inr))
    db.commit()
    db.refresh(booking)
    return booking


@app.patch("/bookings/{booking_id}/status", response_model=BookingRead)
def update_booking_status(
    booking_id: int,
    payload: BookingStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("operator", "conductor")),
):
    if payload.status not in ("boarded", "completed"):
        raise HTTPException(status_code=422, detail="Status must be boarded or completed")
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Unknown booking")
    valid_move = (booking.status == "confirmed" and payload.status == "boarded") or (
        booking.status == "boarded" and payload.status == "completed"
    )
    if not valid_move:
        raise HTTPException(status_code=400, detail="Invalid booking status move")
    booking.status = payload.status
    db.commit()
    db.refresh(booking)
    return booking


@app.post("/bookings/{booking_id}/cancel", response_model=CancellationRead)
def cancel_booking(
    booking_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("passenger")),
):
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Unknown booking")
    if booking.passenger_id != user.id:
        raise HTTPException(status_code=403, detail="Not your booking")
    if booking.status not in ("held", "confirmed"):
        raise HTTPException(status_code=400, detail="Booking cannot be cancelled")
    refund = 0
    if booking.status == "confirmed":
        trip = db.get(Trip, booking.trip_id)
        hours = hours_until(trip.departure_at, DESK_NOW)
        percent = 90 if hours >= 24 else 50 if hours >= 12 else 0
        refund = booking.amount_inr * percent // 100
        if refund > 0:
            db.add(Ledger(booking_id=booking.id, entry_type="refund", amount_inr=refund))
    booking.status = "cancelled"
    db.commit()
    return {"id": booking.id, "status": booking.status, "refund_inr": refund}


@app.get("/operator/summary")
def operator_summary(
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operator")),
):
    charges = db.scalar(select(func.coalesce(func.sum(Ledger.amount_inr), 0)).where(Ledger.entry_type == "charge")) or 0
    refunds = db.scalar(select(func.coalesce(func.sum(Ledger.amount_inr), 0)).where(Ledger.entry_type == "refund")) or 0
    by_status = dict(db.execute(select(Booking.status, func.count(Booking.id)).group_by(Booking.status)).all())
    busiest = db.execute(
        select(Route, func.sum(Booking.seats).label("seat_total"))
        .join(Trip, Trip.route_id == Route.id)
        .join(Booking, Booking.trip_id == Trip.id)
        .where(Booking.status != "cancelled")
        .group_by(Route.id)
        .order_by(func.sum(Booking.seats).desc(), Route.id.asc())
    ).first()
    return {
        "revenue_inr": int(charges) - int(refunds),
        "bookings_by_status": by_status,
        "busiest_route": f"{busiest[0].origin} to {busiest[0].destination}" if busiest else None,
        "busiest_route_seats": int(busiest[1]) if busiest else 0,
    }


@app.post("/operator/release-stale-holds", response_model=ReleaseHoldsRead)
def release_stale_holds(
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles("operator")),
):
    cutoff = (datetime.strptime(DESK_NOW, FMT) - timedelta(minutes=15)).strftime(FMT)
    stale = list(db.scalars(select(Booking).where(
        Booking.status == "held", Booking.created_at < cutoff
    ).order_by(Booking.id)).all())
    ids = [booking.id for booking in stale]
    for booking in stale:
        booking.status = "cancelled"
    db.commit()
    return {"released": len(ids), "booking_ids": ids}


@app.get("/routes/{route_id}/timetable", response_model=list[TimetableTripRead])
def route_timetable(
    route_id: int,
    operator_a: str,
    operator_b: str,
    db: Session = Depends(get_db),
):
    route = db.get(Route, route_id)
    if route is None:
        raise HTTPException(status_code=404, detail="Unknown route")
    departures = {}
    for name in (operator_a, operator_b):
        rows = db.scalars(select(Trip).where(
            Trip.route_id == route_id,
            Trip.departure_at >= DESK_NOW,
            Trip.operator == name,
        ).order_by(Trip.departure_at, Trip.id)).all()
        departures[name] = [
            {"trip_id": trip.id, "operator": trip.operator, "departure_at": trip.departure_at}
            for trip in rows
        ]
    return merge_sorted(departures[operator_a], departures[operator_b], key=lambda item: item["departure_at"])


@app.post("/ai/search", response_model=TripSearchResponse)
def ai_search(payload: TripSearchRequest, db: Session = Depends(get_db)):
    try:
        parsed = extract_trip_query(payload.query)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not parse trip request") from exc
    matches = matching_trips(db, parsed)
    parsed_dict = parsed.model_dump()
    return {"parsed": parsed_dict, "total": len(matches), "trips": matches[:5]}


@app.get("/advisories/search", response_model=list[AdvisoryRead])
def search_advisories(
    q: str = Query(min_length=3),
    top_k: int = Query(default=3, ge=1, le=8),
):
    query_vector = mock_embed(q)
    ranked = []
    for advisory in ADVISORIES:
        content = advisory["title"] + " " + advisory["text"]
        score = cosine_similarity(query_vector, mock_embed(content))
        ranked.append({"id": advisory["id"], "title": advisory["title"], "score": round(score, 4)})
    return sorted(ranked, key=lambda item: (-item["score"], item["id"]))[:top_k]
