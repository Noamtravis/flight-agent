"""Deterministic scoring. The model chooses the weights; code does the math.

Each criterion is normalised to 0..1 across the candidate set (1 = best),
then combined with the weights. Hard filters drop options entirely.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import FlightOption

DEFAULT_WEIGHTS = {"price": 0.5, "duration": 0.3, "stops": 0.2, "departure_time": 0.0}


@dataclass
class Preferences:
    max_stops: int | None = None
    max_price: float | None = None
    earliest_departure_hour: int | None = None  # soft: used by departure_time weight
    latest_departure_hour: int | None = None
    avoid_airlines: list[str] = field(default_factory=list)


@dataclass
class Scored:
    option: FlightOption
    score: float
    breakdown: dict[str, float]


def _norm_low_is_best(value: float, lo: float, hi: float) -> float:
    if hi == lo:
        return 1.0
    return 1 - (value - lo) / (hi - lo)


def _departure_fit(opt: FlightOption, prefs: Preferences) -> float:
    if prefs.earliest_departure_hour is None and prefs.latest_departure_hour is None:
        return 1.0
    try:
        hour = int(opt.departure_time.split(" ")[1].split(":")[0])
    except (IndexError, ValueError):
        return 0.5
    lo = prefs.earliest_departure_hour if prefs.earliest_departure_hour is not None else 0
    hi = prefs.latest_departure_hour if prefs.latest_departure_hour is not None else 23
    if lo <= hour <= hi:
        return 1.0
    distance = min(abs(hour - lo), abs(hour - hi))
    return max(0.0, 1 - distance / 6)  # fades out over 6 hours


def apply_filters(options: list[FlightOption], prefs: Preferences) -> list[FlightOption]:
    avoid = {a.lower() for a in prefs.avoid_airlines}
    return [
        o for o in options
        if (prefs.max_stops is None or o.stops <= prefs.max_stops)
        and (prefs.max_price is None or o.price <= prefs.max_price)
        and not any(a.lower() in avoid for a in o.airlines)
    ]


def rank(options: list[FlightOption], weights: dict[str, float] | None = None,
         prefs: Preferences | None = None) -> list[Scored]:
    prefs = prefs or Preferences()
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    total_w = sum(max(v, 0) for v in w.values()) or 1.0
    w = {k: max(v, 0) / total_w for k, v in w.items()}

    candidates = apply_filters(options, prefs)
    if not candidates:
        return []

    prices = [o.price for o in candidates]
    durations = [o.total_duration_min for o in candidates]
    stops = [o.stops for o in candidates]

    scored: list[Scored] = []
    for o in candidates:
        parts = {
            "price": _norm_low_is_best(o.price, min(prices), max(prices)),
            "duration": _norm_low_is_best(o.total_duration_min, min(durations), max(durations)),
            "stops": _norm_low_is_best(o.stops, min(stops), max(stops)),
            "departure_time": _departure_fit(o, prefs),
        }
        score = sum(w[k] * parts[k] for k in parts)
        scored.append(Scored(o, round(score, 4), {k: round(v, 2) for k, v in parts.items()}))

    # Tie-break on price so results are stable.
    scored.sort(key=lambda s: (-s.score, s.option.price))
    return scored


def dedupe(options: list[FlightOption]) -> list[FlightOption]:
    """Same itinerary can come back from overlapping searches — keep the cheapest."""
    best: dict[tuple, FlightOption] = {}
    for o in options:
        key = (tuple((s.flight_number, s.departure) for s in o.segments), o.return_date)
        if key not in best or o.price < best[key].price:
            best[key] = o
    return list(best.values())
