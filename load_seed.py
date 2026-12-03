"""Repeatably rebuild the local database from the supplied deterministic data."""

import bcrypt

from db import Base, SessionLocal, engine
from models import Booking, Ledger, Route, Trip, User
from seed_data import build


def load() -> None:
    """Drop and recreate tables, then insert the supplied rows in FK order."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    data = build()
    password_hash = bcrypt.hashpw(
        data["demo_password"].encode("utf-8"), bcrypt.gensalt()
    ).decode("utf-8")

    with SessionLocal() as session:
        session.add_all(
            User(**row, password_hash=password_hash) for row in data["users"]
        )
        session.add_all(Route(**row) for row in data["routes"])
        session.add_all(Trip(**row) for row in data["trips"])
        session.add_all(Booking(**row) for row in data["bookings"])
        session.flush()
        session.add_all(
            Ledger(id=index, **row)
            for index, row in enumerate(data["ledger"], start=1)
        )
        session.commit()

    counts = " ".join(
        f"{table}={len(data[table])}"
        for table in ("users", "routes", "trips", "bookings", "ledger")
    )
    print(f"loaded: {counts}")


if __name__ == "__main__":
    load()
