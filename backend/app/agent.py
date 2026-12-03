"""The flight agent: Claude Agent SDK loop + event stream for the UI/CLI.

Events (dicts with a "type") are produced from two places and merged into one
async stream:
  1. the agent loop   -> thinking text, tool calls, final result/cost
  2. the tools        -> per-search progress, ranking, final picks
"""

from __future__ import annotations

import asyncio
import json
import tempfile
import time
import uuid
from datetime import date
from typing import Any, AsyncIterator

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

from .config import settings
from .tools import ALLOWED_TOOLS, SERVER_NAME, Session, build_tools_server

SYSTEM_PROMPT = """You are a flight-search agent. The user describes a trip in free text
(Hebrew or English). Your job: find the 5 best real options and present them.

Today is {today}. Default origin: {origin} (unless the user says otherwise).
Prices are in {currency}.

Workflow:
1. Understand the request: origin, destination, dates or date window, trip length,
   passengers, budget, stops, time-of-day preferences, airlines to avoid,
   and what they care about most (cheap / fast / convenient).
2. Make reasonable assumptions instead of asking. Ask ONE short question only if
   the destination or the travel period is completely missing — then stop, no search.
   - "around Passover", "mid-March", "a week in May" -> resolve to real dates.
   - Flexible dates -> build 2-{max_searches} date combinations spread over the window.
   - Cities with several airports -> comma-separated IATA codes (e.g. LHR,LGW,STN).
3. Call search_flights ONCE with all combinations (they run in parallel).
   Search again only if results are empty or clearly off.
4. Call rank_flights with weights that match the user's priorities
   (e.g. "cheapest" -> price 0.8; "no long layovers" -> duration/stops higher)
   and any hard filters they stated.
5. Call present_top_options with up to 5 picks. Prefer variety where it helps the user
   choose (cheapest, fastest, best balance, nicest times). Each reason: one sentence,
   specific (price/time/stops), in the user's language.
6. End with one short line. Do not repeat the list.

Never invent flights, prices or ids — only use what the tools returned.
Reply in the user's language."""


def build_prompt(messages: list[dict[str, str]]) -> str:
    """Stateless follow-ups: the UI sends the whole short conversation each time."""
    if len(messages) == 1:
        return messages[0]["content"]
    lines = [f"{m['role'].upper()}: {m['content']}" for m in messages]
    return "Conversation so far:\n" + "\n".join(lines) + "\n\nContinue from the last USER message."


def _options(session: Session) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT.format(
            today=date.today().isoformat(),
            origin=settings.default_origin,
            currency=settings.currency,
            max_searches=settings.max_searches_per_request,
        ),
        mcp_servers={SERVER_NAME: build_tools_server(session)},
        tools=[],                      # no built-in tools (no Bash/Read/Write) — only ours
        allowed_tools=ALLOWED_TOOLS,   # auto-approve our tools
        permission_mode="dontAsk",     # anything not pre-approved is denied
        setting_sources=[],            # ignore local CLAUDE.md / settings
        model=settings.model,
        max_turns=settings.max_turns,
        max_budget_usd=settings.max_budget_usd,
        cwd=tempfile.gettempdir(),
    )


class JsonlLog:
    """One JSONL file per request: the raw trace of what the agent did."""

    def __init__(self, request_id: str):
        settings.log_dir.mkdir(parents=True, exist_ok=True)
        self.path = settings.log_dir / f"{request_id}.jsonl"

    def write(self, event: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), **event}, ensure_ascii=False) + "\n")


async def _scripted_demo(session: Session, queue: asyncio.Queue) -> None:
    """DEMO_MODE: replays a fixed plan through the real tools (no LLM, no API key).
    Handy for UI work and as an offline fallback during a live demo."""
    from datetime import timedelta

    from .tools import build_tools

    tools = {t.name: t.handler for t in build_tools(session)}
    start = date.today() + timedelta(days=45)
    plan = [
        ("search_flights", {"searches": [
            {"origin": "TLV", "destination": "BKK",
             "outbound_date": (start + timedelta(days=d)).isoformat(),
             "return_date": (start + timedelta(days=d + 10)).isoformat()} for d in (0, 2, 4)
        ], "max_stops": 1}),
        ("rank_flights", {"weights": {"price": 0.6, "duration": 0.3, "stops": 0.1}, "top_n": 10}),
    ]
    t0 = time.time()
    await asyncio.sleep(1.4)  # "understanding" the request
    ranked: list[dict[str, Any]] = []
    for name, args in plan:
        await queue.put({"type": "tool_call", "tool": name, "input": args})
        await asyncio.sleep(0.9)
        res = await tools[name](args)
        if name == "rank_flights":
            ranked = json.loads(res["content"][0]["text"])
    top = ranked[:5]
    cheapest = min(top, key=lambda r: float(r["price"].split()[0]))["id"] if top else None
    fastest = min(top, key=lambda r: r["duration_h"])["id"] if top else None

    def label(i: int, r: dict[str, Any]) -> str:
        if i == 0:
            return "Best balance"
        if r["id"] == cheapest:
            return "Cheapest"
        if r["id"] == fastest:
            return "Fastest"
        return "Good alternative"

    picks = [{"id": r["id"], "headline": label(i, r),
              "reason": f"{r['price']}, {r['duration_h']}h total, {r['stops']} stop(s) via {', '.join(r['via']) or 'direct'}."}
             for i, r in enumerate(top)]
    await queue.put({"type": "tool_call", "tool": "present_top_options", "input": {}})
    await asyncio.sleep(1.0)
    await tools["present_top_options"]({"summary": "Demo run (scripted, mock data): Tel Aviv → Bangkok, 10 nights.", "options": picks})
    await queue.put({"type": "done", "ok": True, "cost_usd": 0.0, "duration_ms": int((time.time() - t0) * 1000),
                     "turns": 3, "searches": session.searches_used})


async def run_agent(messages: list[dict[str, str]]) -> AsyncIterator[dict[str, Any]]:
    request_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    log = JsonlLog(request_id)
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
    session = Session(emit=queue.put)

    async def worker() -> None:
        try:
            if settings.demo_mode:
                await queue.put({"type": "start", "request_id": request_id, "mock": True})
                await _scripted_demo(session, queue)
                return
            await queue.put({"type": "start", "request_id": request_id, "mock": settings.mock_flights})
            async with ClaudeSDKClient(options=_options(session)) as client:
                await client.query(build_prompt(messages))
                async for msg in client.receive_response():
                    if isinstance(msg, AssistantMessage):
                        for block in msg.content:
                            if isinstance(block, TextBlock) and block.text.strip():
                                await queue.put({"type": "text", "text": block.text})
                            elif isinstance(block, ToolUseBlock):
                                await queue.put({
                                    "type": "tool_call",
                                    "tool": block.name.removeprefix(f"mcp__{SERVER_NAME}__"),
                                    "input": block.input,
                                })
                    elif isinstance(msg, ResultMessage):
                        await queue.put({
                            "type": "done",
                            "ok": not msg.is_error,
                            "cost_usd": msg.total_cost_usd,
                            "duration_ms": msg.duration_ms,
                            "turns": msg.num_turns,
                            "searches": session.searches_used,
                        })
        except Exception as exc:  # surface any failure to the client instead of hanging
            await queue.put({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
        finally:
            await queue.put(None)

    task = asyncio.create_task(worker())
    try:
        while (event := await queue.get()) is not None:
            log.write(event)
            yield event
    finally:
        if not task.done():
            task.cancel()
