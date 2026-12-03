"""Offline LLM adapter. The graded default uses the supplied deterministic mock."""

import json
import os

from pydantic import BaseModel

from mock_llm import mock_parse_trip_request


class TripQuery(BaseModel):
    origin: str | None = None
    destination: str | None = None
    max_fare_inr: int | None = None
    bus_type: str | None = None


def extract_trip_query(text: str) -> TripQuery:
    mode = os.getenv("LLM_MODE", "mock").lower()
    if mode != "mock":
        raise RuntimeError(f"Unsupported LLM_MODE: {mode}")
    reply = mock_parse_trip_request(text)
    if not reply:
        raise ValueError("The model could not understand the trip request")
    return TripQuery.model_validate_json(reply)
