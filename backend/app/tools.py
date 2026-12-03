"""The agent's tools, exposed to Claude through an in-process MCP server.

A fresh server is built per request so every tool closes over its own
`Session` (found options, search budget, event queue) — no global state.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import httpx
from claude_agent_sdk import create_sdk_mcp_server, tool

from .config import settings
from .flights_client import FlightSearchError, SearchRequest, search_flights
from .models import FlightOption
from .ranking import Preferences, dedupe, rank

SERVER_NAME = "flights"
TOOL_NAMES = ["search_flights", "rank_flights", "present_top_options"]
ALLOWED_TOOLS = [f"mcp__{SERVER_NAME}__{n}" for n in TOOL_NAMES]

Emit = Callable[[dict[str, Any]], Awaitable[None]]


@dataclass
class Session:
    emit: Emit
    options: dict[str, FlightOption] = field(default_factory=dict)
    searches_used: int = 0
    presented: list[dict[str, Any]] | None = None

    def add(self, opt: FlightOption) -> FlightOption:
        opt.id = f"F{len(self.options) + 1}"
        self.options[opt.id] = opt
        return opt


def _text(payload: Any, is_error: bool = False) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    result: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
    if is_error:
        result["is_error"] = True
    return result


# --- JSON schemas ------------------------------------------------------------
SEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "searches": {
            "type": "array",
            "description": "One entry per date combination. All run in parallel.",
            "minItems": 1,
            "items": {
                "type": "object",
                "properties": {
                    "origin": {"type": "string", "description": "IATA code(s), comma separated, e.g. TLV"},
                    "destination": {"type": "string", "description": "IATA code(s), comma separated, e.g. LHR,LGW"},
                    "outbound_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "return_date": {"type": "string", "description": "YYYY-MM-DD, omit for one way"},
                },
                "required": ["origin", "destination", "outbound_date"],
            },
        },
        "adults": {"type": "integer", "minimum": 1, "default": 1},
        "max_stops": {"type": "integer", "minimum": 0, "maximum": 2, "description": "Omit for any"},
        "max_price": {"type": "integer", "description": "Total price cap in the session currency"},
    },
    "required": ["searches"],
}

RANK_SCHEMA = {
    "type": "object",
    "properties": {
        "weights": {
            "type": "object",
            "description": "Relative importance, 0..1 each. Reflect what the user said they care about.",
            "properties": {
                "price": {"type": "number"},
                "duration": {"type": "number"},
                "stops": {"type": "number"},
                "departure_time": {"type": "number"},
            },
        },
        "max_stops": {"type": "integer"},
        "max_price": {"type": "number"},
        "earliest_departure_hour": {"type": "integer", "minimum": 0, "maximum": 23},
        "latest_departure_hour": {"type": "integer", "minimum": 0, "maximum": 23},
        "avoid_airlines": {"type": "array", "items": {"type": "string"}},
        "top_n": {"type": "integer", "default": 10, "maximum": 20},
    },
}

PRESENT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "One or two sentences, in the user's language"},
        "options": {
            "type": "array",
            "minItems": 1,
            "maxItems": 5,
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "Option id from search/rank results, e.g. F12"},
                    "headline": {"type": "string", "description": "Short label, e.g. 'Cheapest' / 'Fastest'"},
                    "reason": {"type": "string", "description": "Why this option, one sentence, user's language"},
                },
                "required": ["id", "headline", "reason"],
            },
        },
    },
    "required": ["summary", "options"],
}


def build_tools(session: Session):
    @tool(
        "search_flights",
        "Search live flight prices (Google Flights). Pass ALL date combinations in one call — "
        "they run in parallel. Returns a compact list of options with ids.",
        SEARCH_SCHEMA,
    )
    async def search_flights_tool(args: dict[str, Any]) -> dict[str, Any]:
        searches = args["searches"]
        budget = settings.max_searches_per_request - session.searches_used
        if budget <= 0:
            return _text("Search budget for this request is used up. Rank what you already have.", True)
        if len(searches) > budget:
            searches = searches[:budget]
        session.searches_used += len(searches)

        reqs = [
            SearchRequest(
                origin=s["origin"].upper().replace(" ", ""),
                destination=s["destination"].upper().replace(" ", ""),
                outbound_date=s["outbound_date"],
                return_date=s.get("return_date") or None,
                adults=int(args.get("adults", 1)),
                max_stops=args.get("max_stops"),
                max_price=args.get("max_price"),
            )
            for s in searches
        ]

        sem = asyncio.Semaphore(settings.max_parallel_searches)

        async with httpx.AsyncClient(timeout=40) as client:
            async def run(req: SearchRequest):
                async with sem:
                    await session.emit({"type": "search_started", "label": req.label()})
                    try:
                        found = await search_flights(req, client)
                        await session.emit({"type": "search_done", "label": req.label(), "count": len(found)})
                        return req, found, None
                    except FlightSearchError as exc:
                        await session.emit({"type": "search_failed", "label": req.label(), "error": str(exc)})
                        return req, [], str(exc)

            results = await asyncio.gather(*(run(r) for r in reqs))

        report = []
        for req, found, error in results:
            added = [session.add(o) for o in dedupe(found)]
            # Keep the model's context small: cheapest 8 per search is plenty to reason over.
            preview = sorted(added, key=lambda o: o.price)[:8]
            report.append({
                "search": req.label(),
                "error": error,
                "total_found": len(added),
                "cheapest": [o.compact() for o in preview],
            })
        return _text({
            "results": report,
            "searches_left": settings.max_searches_per_request - session.searches_used,
            "note": "All found options are stored; use rank_flights to score them.",
        })

    @tool(
        "rank_flights",
        "Score ALL options found so far with weights that reflect the user's priorities. "
        "Deterministic math; returns the top_n with a score breakdown.",
        RANK_SCHEMA,
    )
    async def rank_flights_tool(args: dict[str, Any]) -> dict[str, Any]:
        if not session.options:
            return _text("No options yet — call search_flights first.", True)
        prefs = Preferences(
            max_stops=args.get("max_stops"),
            max_price=args.get("max_price"),
            earliest_departure_hour=args.get("earliest_departure_hour"),
            latest_departure_hour=args.get("latest_departure_hour"),
            avoid_airlines=args.get("avoid_airlines") or [],
        )
        scored = rank(list(session.options.values()), args.get("weights"), prefs)
        top = scored[: int(args.get("top_n", 10))]
        await session.emit({"type": "ranked", "candidates": len(scored), "weights": args.get("weights")})
        if not top:
            return _text("No option passes these filters. Relax a filter or search other dates.", True)
        return _text([{**s.option.compact(), "score": s.score, "breakdown": s.breakdown} for s in top])

    @tool(
        "present_top_options",
        "Show the final picks to the user (max 5). Call exactly once, at the end.",
        PRESENT_SCHEMA,
    )
    async def present_tool(args: dict[str, Any]) -> dict[str, Any]:
        unknown = [o["id"] for o in args["options"] if o["id"] not in session.options]
        if unknown:
            return _text(f"Unknown ids {unknown}. Use ids returned by search_flights / rank_flights.", True)
        picks = [
            {**session.options[o["id"]].to_dict(), "headline": o["headline"], "reason": o["reason"]}
            for o in args["options"][:5]
        ]
        session.presented = picks
        await session.emit({"type": "results", "summary": args["summary"], "options": picks})
        return _text("Shown to the user. Finish with one short closing line, no repetition of the list.")

    return [search_flights_tool, rank_flights_tool, present_tool]


def build_tools_server(session: Session):
    return create_sdk_mcp_server(name=SERVER_NAME, version="1.0.0", tools=build_tools(session))
