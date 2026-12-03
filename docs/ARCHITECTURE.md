# Architecture

![architecture](architecture.svg)

Flight Agent turns a free-text trip request into the five best real flight options. It is a small system with one idea at its centre: **the model decides, the code computes**. Claude handles everything that needs judgement (understanding the request, planning searches, weighting what matters, explaining picks), while plain Python does everything that must be exact (calling the fare API, scoring, validating, streaming).

---

## 1. Components

| Component | File(s) | Responsibility |
|---|---|---|
| **React UI** | `frontend/src/App.tsx`, `components/*` | Input, magic loader, result cards, live trace. Reads the SSE stream and derives UI state from events. |
| **SSE client** | `frontend/src/api.ts` | `fetch` + `ReadableStream` parser (EventSource only supports GET; we need POST with a body). |
| **Loader state** | `frontend/src/progress.ts` | Pure function `events → {stage, searches, ratio}` driving the animation from real progress. |
| **HTTP API** | `backend/app/server.py` | `POST /api/search` → `text/event-stream`; `GET /api/health`; serves `frontend/dist` in one-process mode. |
| **Agent runner** | `backend/app/agent.py` | Builds `ClaudeAgentOptions`, runs the Agent SDK loop, merges agent + tool events into one async stream, writes the JSONL log. Also the scripted `DEMO_MODE`. |
| **Tools (MCP)** | `backend/app/tools.py` | `search_flights`, `rank_flights`, `present_top_options`, exposed through an **in-process MCP server** built per request. |
| **Flight client** | `backend/app/flights_client.py` | SerpApi Google Flights call, response normalisation, TTL cache, deterministic mock data. |
| **Ranking** | `backend/app/ranking.py` | Normalised multi-criteria scoring, hard filters, dedupe. No LLM involved. |
| **Config** | `backend/app/config.py` | Env-driven settings: model, budgets, parallelism, modes. |

---

## 2. Request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant U as User (React)
    participant A as FastAPI
    participant L as Claude agent
    participant T as MCP tools
    participant S as SerpApi

    U->>A: POST /api/search {messages}
    A->>L: run_agent(messages) — new Session + MCP server
    A-->>U: SSE start
    L->>L: parse intent, resolve dates & airports
    L->>T: search_flights([date combos…])
    par parallel, semaphore-limited
        T->>S: GET google_flights (combo 1)
        T->>S: GET google_flights (combo N)
    end
    T-->>A: search_started / search_done (per combo)
    A-->>U: SSE progress → loader orbs + bar
    T-->>L: compact list (cheapest 8 per combo, with ids)
    L->>T: rank_flights(weights, filters)
    T-->>L: top N with score breakdown
    L->>T: present_top_options(≤5 ids + reasons)
    T-->>A: results (full option data)
    A-->>U: SSE results → cards
    L-->>A: ResultMessage (turns, cost, duration)
    A-->>U: SSE done → trace stats
```

**Typical run:** 3–4 model turns, 1 tool round-trip per stage, 3–8 fare searches in parallel.

---

## 3. Event protocol (SSE)

Every line is `data: <json>\n\n`. The UI is a pure function of this stream, and the same events go to `backend/logs/<request_id>.jsonl`.

| `type` | Emitted by | Payload |
|---|---|---|
| `start` | runner | `request_id`, `mock` |
| `text` | agent | `text` — a clarifying question or closing line |
| `tool_call` | agent | `tool`, `input` |
| `search_started` / `search_done` / `search_failed` | `search_flights` | `label`, `count` / `error` |
| `ranked` | `rank_flights` | `candidates`, `weights` |
| `results` | `present_top_options` | `summary`, `options[]` (full `FlightOption` + `headline`, `reason`) |
| `done` | runner | `ok`, `turns`, `searches`, `duration_ms`, `cost_usd` |
| `error` | runner | `message` |

Two producers write to **one `asyncio.Queue`**: the agent loop (text, tool calls, result) and the tools themselves (fine-grained progress). The HTTP handler just drains the queue. This is what lets the loader show "2/3 searches · 19 options" while the model is still waiting on a tool result.

---

## 4. Tools — contracts

### `search_flights`
```jsonc
{ "searches": [{ "origin": "TLV", "destination": "BKK", "outbound_date": "2027-04-18", "return_date": "2027-04-28" }],
  "adults": 1, "max_stops": 1, "max_price": 4000 }
```
- All combinations in **one call**; run with `asyncio.gather` under a semaphore (`MAX_PARALLEL_SEARCHES`).
- **Budget:** `MAX_SEARCHES_PER_REQUEST` across the whole request; extra combos are dropped and the model is told.
- **Cache:** in-memory TTL keyed on all request params.
- **Dedupe:** the same itinerary from overlapping searches keeps the cheapest.
- **Context control:** every option is stored server-side in the `Session`; the model only sees the cheapest 8 per search in a compact shape (`id, route, dates, price, duration_h, stops, via, airlines, departs, arrives`).

### `rank_flights`
```jsonc
{ "weights": { "price": 0.7, "duration": 0.2, "stops": 0.1, "departure_time": 0 },
  "max_stops": 1, "earliest_departure_hour": 7, "avoid_airlines": ["Wizz Air"], "top_n": 10 }
```
Scores **all** stored options, not just what the model saw.

### `present_top_options`
```jsonc
{ "summary": "…", "options": [{ "id": "F12", "headline": "Cheapest", "reason": "…" }] }
```
Validates that every `id` exists, so the model **cannot invent a flight or a price**. On success it emits the `results` event with full server-side data.

---

## 5. Ranking

For each criterion *c* ∈ {price, duration, stops} across the candidate set:

```
norm_c(o) = 1 − (value_c(o) − min_c) / (max_c − min_c)        # 1 = best, 0 = worst
```

The departure-time criterion is a soft window: 1 inside `[earliest, latest]`, fading linearly to 0 over 6 hours outside it.

```
score(o) = Σ  w_c · norm_c(o)          with weights normalised to sum to 1
```

Hard filters (`max_stops`, `max_price`, `avoid_airlines`) remove options before scoring. Ties break on price. Every result carries its per-criterion breakdown, so the model's one-line reason can be grounded in numbers.

**Why not let the model rank?** Over ~50 options, LLM ranking is slow, costly and non-deterministic. Turning intent into weights is the part that needs language understanding.

---

## 6. Agent configuration

```python
ClaudeAgentOptions(
    system_prompt=…,                # workflow, date rules, "never invent flights"
    mcp_servers={"flights": server},# per-request in-process MCP server
    tools=[],                       # no built-in tools at all (no Bash, no files)
    allowed_tools=[…our 3 tools…],  # auto-approved
    permission_mode="dontAsk",      # anything else is denied, never prompted
    setting_sources=[],             # ignore local CLAUDE.md / settings
    model="sonnet", max_turns=12, max_budget_usd=0.5,
)
```

**Prompt strategy.** The system prompt holds the behaviour: a 6-step workflow, how to resolve fuzzy dates, multi-airport cities, how to map priorities to weights, and to answer in the user's language. The user message is passed through as-is. Follow-ups are stateless: the UI resends the short conversation and the backend flattens it into one prompt.

**Clarifying questions.** The agent asks only when the destination or the travel period is missing entirely, and otherwise makes reasonable assumptions. A question arrives as a `text` event with no `results`, and the UI keeps that conversation for the next message.

---

## 7. Guardrails & failure modes

| Risk | Mitigation |
|---|---|
| Hallucinated flights/prices | Final output only via `present_top_options`, ids validated against the session store |
| Runaway cost | Search budget, parallelism cap, TTL cache, `max_turns`, `max_budget_usd` |
| Tool misuse / escalation | No built-in tools; allowlist; `dontAsk` |
| Fare API error / no results | Per-search error returned to the model (`search_failed` event); the run continues with the other combos |
| Filters too strict | `rank_flights` returns an error telling the model to relax a filter or search other dates |
| Agent crash / auth error | Caught in the worker → `error` event; the stream always terminates |
| Client disconnect | Stop button aborts the fetch; the worker task is cancelled in `finally` |
| No network at demo time | `DEMO_MODE=1` runs the real tools on mock data with a scripted plan |

---

## 8. Modes

| Mode | Trigger | Model | Flights |
|---|---|---|---|
| Live | `SERPAPI_KEY` set | Claude | SerpApi (Google Flights) |
| Mock | no `SERPAPI_KEY` / `MOCK_FLIGHTS=1` | Claude | deterministic generator, same request → same results |
| Demo | `DEMO_MODE=1` | none (scripted) | mock |

---

## 9. Design decisions

| Decision | Alternatives considered | Why |
|---|---|---|
| Parallel tool call | Sub-agent per date combo | The work is I/O-bound, not reasoning. `gather` is faster and far cheaper. Sub-agents fit when each branch needs its own reasoning (for example, per-destination research). |
| In-process MCP server | External stdio/HTTP MCP server | No IPC, one deployable, and tools can close over per-request state. Can be extracted later without changing the tool contracts. |
| SSE | WebSockets, polling | One-way server→client stream over plain HTTP; simple to proxy and debug. |
| SerpApi | Amadeus, Duffel, Skyscanner | Amadeus Self-Service closed (July 2026); Duffel test mode is sandbox data; Skyscanner is partner-gated. SerpApi has real fares and a self-serve free tier. |
| Stateless follow-ups | Server-side sessions | Short conversations; no session store needed for a demo. |

---

## 10. Scaling path

- **State:** move the cache and sessions to Redis, so instances can run behind a load balancer.
- **Concurrency:** each request runs its own agent subprocess. Cap concurrent agents per instance and queue the overflow.
- **Cost:** route parsing to a smaller model and keep the larger one for the final picks; cache popular routes.
- **Quality:** an eval set of free-text requests with expected intent (dates, airports, filters), run in CI against prompt changes.
- **Features:** return-leg details (`departure_token`), price-drop alerts on a schedule, multi-city trips.
