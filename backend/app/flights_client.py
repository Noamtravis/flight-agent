"""Flight search against SerpApi's Google Flights engine (live prices).

Falls back to deterministic mock data when no SERPAPI_KEY is set, so the
agent can be developed and demoed without spending searches.
"""

from __future__ import annotations

import asyncio
import hashlib
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import httpx

from .config import settings
from .models import FlightOption, Segment

SERPAPI_URL = "https://serpapi.com/search.json"

# SerpApi "stops" param: 0 any, 1 nonstop only, 2 one stop or fewer, 3 two stops or fewer
STOPS_PARAM = {None: 0, 0: 1, 1: 2, 2: 3}


@dataclass(frozen=True)
class SearchRequest:
    origin: str
    destination: str
    outbound_date: str
    return_date: str | None = None
    adults: int = 1
    max_stops: int | None = None
    max_price: int | None = None
    currency: str = settings.currency

    def cache_key(self) -> str:
        return "|".join(str(v) for v in (
            self.origin, self.destination, self.outbound_date, self.return_date,
            self.adults, self.max_stops, self.max_price, self.currency,
        ))

    def label(self) -> str:
        back = f" ↩ {self.return_date}" if self.return_date else ""
        return f"{self.origin}→{self.destination} {self.outbound_date}{back}"


class FlightSearchError(Exception):
    pass


# --- simple in-memory TTL cache -------------------------------------------
_cache: dict[str, tuple[float, list[FlightOption]]] = {}


def _cache_get(key: str) -> list[FlightOption] | None:
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < settings.cache_ttl_seconds:
        return hit[1]
    return None


def _cache_put(key: str, value: list[FlightOption]) -> None:
    _cache[key] = (time.time(), value)


# --- public API ------------------------------------------------------------
async def search_flights(req: SearchRequest, client: httpx.AsyncClient | None = None) -> list[FlightOption]:
    cached = _cache_get(req.cache_key())
    if cached is not None:
        return cached

    if settings.mock_flights:
        await asyncio.sleep(random.uniform(0.4, 1.4))  # feel like a real network call
        options = mock_search(req)
    else:
        options = await _serpapi_search(req, client)

    _cache_put(req.cache_key(), options)
    return options


async def _serpapi_search(req: SearchRequest, client: httpx.AsyncClient | None) -> list[FlightOption]:
    params: dict[str, Any] = {
        "engine": "google_flights",
        "api_key": settings.serpapi_key,
        "departure_id": req.origin,
        "arrival_id": req.destination,
        "outbound_date": req.outbound_date,
        "type": 1 if req.return_date else 2,  # 1 round trip, 2 one way
        "adults": req.adults,
        "currency": req.currency,
        "hl": "en",
        "stops": STOPS_PARAM.get(req.max_stops, 0),
    }
    if req.return_date:
        params["return_date"] = req.return_date
    if req.max_price:
        params["max_price"] = req.max_price

    own_client = client is None
    client = client or httpx.AsyncClient(timeout=40)
    try:
        resp = await client.get(SERPAPI_URL, params=params)
    except httpx.HTTPError as exc:
        raise FlightSearchError(f"network error: {exc}") from exc
    finally:
        if own_client:
            await client.aclose()

    if resp.status_code != 200:
        raise FlightSearchError(f"SerpApi HTTP {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    if "error" in data:
        # e.g. "Google Flights hasn't returned any results for this query."
        if "hasn't returned any results" in data["error"]:
            return []
        raise FlightSearchError(data["error"])
    return parse_serpapi(data, req)


def parse_serpapi(data: dict[str, Any], req: SearchRequest) -> list[FlightOption]:
    """Normalise SerpApi's best_flights + other_flights into FlightOption list."""
    url = data.get("search_metadata", {}).get("google_flights_url", "")
    out: list[FlightOption] = []
    for bucket, is_best in (("best_flights", True), ("other_flights", False)):
        for item in data.get(bucket, []) or []:
            if "price" not in item or not item.get("flights"):
                continue  # Google sometimes omits a price ("price unavailable")
            segments = [
                Segment(
                    airline=f.get("airline", ""),
                    flight_number=f.get("flight_number", ""),
                    from_airport=f.get("departure_airport", {}).get("id", ""),
                    to_airport=f.get("arrival_airport", {}).get("id", ""),
                    departure=f.get("departure_airport", {}).get("time", ""),
                    arrival=f.get("arrival_airport", {}).get("time", ""),
                    duration_min=int(f.get("duration", 0)),
                )
                for f in item["flights"]
            ]
            airlines = list(dict.fromkeys(s.airline for s in segments if s.airline))
            out.append(FlightOption(
                id="",  # assigned by the session store
                origin=req.origin,
                destination=req.destination,
                outbound_date=req.outbound_date,
                return_date=req.return_date,
                price=float(item["price"]),
                currency=req.currency,
                total_duration_min=int(item.get("total_duration") or sum(s.duration_min for s in segments)),
                stops=len(segments) - 1,
                airlines=airlines,
                segments=segments,
                layovers=[l.get("id", "") for l in item.get("layovers", []) or []],
                google_flights_url=url,
                is_google_best=is_best,
            ))
    return out


# --- mock data -------------------------------------------------------------
_MOCK_AIRLINES = ["El Al", "Turkish Airlines", "Emirates", "Lufthansa", "Wizz Air",
                  "Ethiopian", "flydubai", "Aegean", "ITA Airways", "Arkia"]
_MOCK_HUBS = ["IST", "DXB", "FRA", "ATH", "ADD", "MUC", "VIE", "FCO"]


def mock_search(req: SearchRequest) -> list[FlightOption]:
    """Deterministic fake results (same request -> same results)."""
    seed = int(hashlib.sha256(req.cache_key().encode()).hexdigest()[:8], 16)
    rnd = random.Random(seed)
    base_price = rnd.randint(900, 2600) * (1.8 if req.return_date else 1) * req.adults
    route_minutes = rnd.randint(200, 700)  # stable per route+dates
    options: list[FlightOption] = []
    for i in range(rnd.randint(8, 14)):
        stops = rnd.choices([0, 1, 2], weights=[3, 5, 2])[0]
        if req.max_stops is not None and stops > req.max_stops:
            continue
        dep = datetime.fromisoformat(req.outbound_date) + timedelta(hours=rnd.randint(0, 23), minutes=rnd.choice([0, 15, 30, 45]))
        total = route_minutes + rnd.randint(-20, 40) + stops * rnd.randint(150, 480)
        airline = rnd.choice(_MOCK_AIRLINES)
        hubs = rnd.sample(_MOCK_HUBS, stops)
        stops_chain = [req.origin, *hubs, req.destination]
        seg_dur = total // (stops + 1)
        segments, t = [], dep
        for a, b in zip(stops_chain, stops_chain[1:]):
            arr = t + timedelta(minutes=seg_dur)
            segments.append(Segment(airline, f"{airline[:2].upper()} {rnd.randint(100, 999)}", a, b,
                                    t.strftime("%Y-%m-%d %H:%M"), arr.strftime("%Y-%m-%d %H:%M"), seg_dur))
            t = arr
        price = base_price * (1.35 - 0.2 * stops) * rnd.uniform(0.75, 1.3)
        if req.max_price and price > req.max_price:
            continue
        options.append(FlightOption(
            id="", origin=req.origin, destination=req.destination,
            outbound_date=req.outbound_date, return_date=req.return_date,
            price=round(price), currency=req.currency, total_duration_min=total,
            stops=stops, airlines=[airline], segments=segments, layovers=hubs,
            google_flights_url="https://www.google.com/travel/flights",
            is_google_best=i < 3, is_mock=True,
        ))
    return options
