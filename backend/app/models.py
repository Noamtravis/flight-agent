"""Domain models shared by the flight client, ranking and the agent tools."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Segment:
    airline: str
    flight_number: str
    from_airport: str
    to_airport: str
    departure: str  # "YYYY-MM-DD HH:MM" (local time)
    arrival: str
    duration_min: int


@dataclass
class FlightOption:
    id: str
    origin: str
    destination: str
    outbound_date: str
    return_date: str | None
    price: float
    currency: str
    total_duration_min: int
    stops: int
    airlines: list[str]
    segments: list[Segment]
    layovers: list[str] = field(default_factory=list)  # airport codes
    google_flights_url: str = ""
    is_google_best: bool = False  # Google put it in "best_flights"
    is_mock: bool = False

    @property
    def departure_time(self) -> str:
        return self.segments[0].departure if self.segments else ""

    @property
    def arrival_time(self) -> str:
        return self.segments[-1].arrival if self.segments else ""

    def compact(self) -> dict[str, Any]:
        """Small view for the model: only the fields it needs to reason."""
        return {
            "id": self.id,
            "route": f"{self.origin}->{self.destination}",
            "dates": f"{self.outbound_date}" + (f" / back {self.return_date}" if self.return_date else ""),
            "price": f"{round(self.price)} {self.currency}",
            "duration_h": round(self.total_duration_min / 60, 1),
            "stops": self.stops,
            "via": self.layovers,
            "airlines": self.airlines,
            "departs": self.departure_time,
            "arrives": self.arrival_time,
        }

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["departure_time"] = self.departure_time
        data["arrival_time"] = self.arrival_time
        return data
