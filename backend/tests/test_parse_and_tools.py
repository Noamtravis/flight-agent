import json
from pathlib import Path

import pytest

from app.flights_client import SearchRequest, parse_serpapi
from app.tools import Session, build_tools

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "serpapi_sample.json").read_text())


def test_parse_serpapi_sample():
    req = SearchRequest("TLV", "BKK", "2027-04-20", "2027-04-30")
    options = parse_serpapi(FIXTURE, req)
    assert len(options) == 3  # the item without a price is skipped
    first = options[0]
    assert first.is_google_best and first.price == 3120
    assert first.stops == 1 and first.layovers == ["DXB"]
    assert first.airlines == ["Emirates"]
    assert first.departure_time == "2027-04-20 15:05"
    assert first.google_flights_url.startswith("https://www.google.com/travel/flights")
    assert options[1].stops == 0


def _tools(session):
    return {t.name: t.handler for t in build_tools(session)}


@pytest.mark.asyncio
async def test_full_tool_flow_with_mock_data(monkeypatch):
    events = []

    async def emit(e):
        events.append(e)

    session = Session(emit=emit)
    tools = _tools(session)

    res = await tools["search_flights"]({"searches": [
        {"origin": "TLV", "destination": "BKK", "outbound_date": "2027-04-18", "return_date": "2027-04-28"},
        {"origin": "TLV", "destination": "BKK", "outbound_date": "2027-04-20", "return_date": "2027-04-30"},
    ]})
    payload = json.loads(res["content"][0]["text"])
    assert len(payload["results"]) == 2 and session.options
    assert sum(e["type"] == "search_done" for e in events) == 2

    res = await tools["rank_flights"]({"weights": {"price": 0.8, "duration": 0.2}, "top_n": 5})
    ranked = json.loads(res["content"][0]["text"])
    assert len(ranked) == 5 and ranked[0]["score"] >= ranked[-1]["score"]

    res = await tools["present_top_options"]({"summary": "ok", "options": [
        {"id": r["id"], "headline": "x", "reason": "y"} for r in ranked
    ]})
    assert "is_error" not in res
    results = [e for e in events if e["type"] == "results"][0]
    assert len(results["options"]) == 5 and results["options"][0]["segments"]


@pytest.mark.asyncio
async def test_present_rejects_unknown_ids():
    async def emit(e):
        pass

    tools = _tools(Session(emit=emit))
    res = await tools["present_top_options"]({"summary": "x", "options": [{"id": "F999", "headline": "a", "reason": "b"}]})
    assert res.get("is_error")


@pytest.mark.asyncio
async def test_search_budget_is_enforced(monkeypatch):
    async def emit(e):
        pass

    session = Session(emit=emit)
    session.searches_used = 999
    res = await _tools(session)["search_flights"]({"searches": [
        {"origin": "TLV", "destination": "BKK", "outbound_date": "2027-04-18"}]})
    assert res.get("is_error")
