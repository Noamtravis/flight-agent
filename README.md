<div align="center">

# ✈️ Flight Agent

**Tell it where and when, in plain words. It searches live fares, weighs every option, and hands you the best five.**

*Claude Agent SDK · in-process MCP tools · FastAPI + SSE · React*

![home](docs/home.png)

</div>

> *"בנגקוק בפסח, שבוע וחצי, עד 4000 ש״ח, מקסימום עצירה אחת"*
> *"London long weekend end of January, cheapest possible"*

---

## What it does

1. **Understands** a free-text request in Hebrew or English: destination, fuzzy dates ("around Passover"), trip length, budget, stops, time of day, and what you care about most.
2. **Plans** the date combinations worth checking and the right airports. It asks a question only if the destination or the travel period is missing.
3. **Searches** live Google Flights fares for every combination **in parallel**.
4. **Ranks** every option with deterministic scoring. The model sets the weights to match your priorities, and code does the math.
5. **Presents** the top 5, each with a one-line reason and a link to book.

While it works, you can watch it: a live loader shows the real stage (understand → search → rank → pick), each parallel search lights up as it finishes, and an **agent trace** lists every tool call, the ranking weights, turns, time and cost.

| Live progress | Top 5 |
|---|---|
| ![loader](docs/loader.png) | ![results](docs/results.png) |

---

## Architecture

![architecture](docs/architecture.svg)

**The core idea: the model decides, the code computes.**

| Claude (judgement) | Python (exactness) |
|---|---|
| Parse intent, resolve fuzzy dates & airports | Call the fare API, in parallel, with cache and budget |
| Choose ranking weights from what the user said | Normalise & score every option, apply hard filters |
| Pick a varied top 5 and explain each one | Validate ids, so no invented flights or prices |

Full details in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**: request lifecycle (sequence diagram), the SSE event protocol, tool contracts, the ranking formula, guardrails and failure modes, design decisions and a scaling path.

### The three tools

| Tool | What it does |
|---|---|
| `search_flights` | All date combos in one call → `asyncio.gather` under a semaphore, TTL cache, per-request search budget, dedupe. Returns a **compact** view to keep the model's context small. |
| `rank_flights` | Weighted, normalised scoring over **all** found options + filters (stops, price, airlines, departure window). Returns a score breakdown. |
| `present_top_options` | Typed final answer (≤5 ids + reasons). Rejects unknown ids and pushes the `results` event to the UI. |

### Key decisions

- **Parallel tool call over sub-agents.** Searching dates is I/O, not reasoning, so `gather` is faster and much cheaper. Sub-agents would fit if each branch needed its own reasoning.
- **Final answer through a tool.** This gives structured, validated output instead of parsing prose.
- **Least privilege.** `tools=[]` (no Bash/files), an allowlist for our three tools, `permission_mode="dontAsk"`, `setting_sources=[]`.
- **Cost guardrails.** Search budget, parallelism cap, cache, `max_turns`, `max_budget_usd`.
- **Observability.** Every event is streamed to the UI **and** written to `backend/logs/<request>.jsonl`.
- **SerpApi for data.** It gives real, live Google Flights fares with a free tier. Amadeus Self-Service shut down in July 2026, and Duffel's test mode is sandbox data.

---

## Quick start

**Requirements:** Python 3.10+, Node 18+.

```bash
./setup.sh
./run.sh
```

`setup.sh` creates the venv, installs everything, builds the UI, then asks for your Claude login and (optionally) a SerpApi key. `run.sh` opens **http://localhost:8000**.

No keys at all? Run `./run.sh demo` for a scripted offline run through the real tools.

### Keys

| Key | Where | Needed for |
|---|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | `claude setup-token` (uses your Claude subscription) | the agent, **or** |
| `ANTHROPIC_API_KEY` | [platform.claude.com](https://platform.claude.com) → Settings → API keys | the agent (takes precedence if both are set) |
| `SERPAPI_KEY` | [serpapi.com](https://serpapi.com) → Dashboard | live prices (without it: mock data) |

A subscription token is fine for running it yourself. Anything offered to other users should use an API key.

### Manual setup

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # fill the keys
uvicorn app.server:app --reload --port 8000

cd ../frontend                  # second terminal, for hot reload on :5173
npm install && npm run dev
```

### CLI

```bash
cd backend && .venv/bin/python -m app.cli "Athens long weekend in April, no night flights"
```

### Modes

| Mode | How | Model | Flights |
|---|---|---|---|
| Live | `SERPAPI_KEY` set | Claude | SerpApi · Google Flights |
| Mock | no `SERPAPI_KEY` or `MOCK_FLIGHTS=1` | Claude | deterministic fake data |
| Demo | `./run.sh demo` / `DEMO_MODE=1` | none, scripted | mock |

### Configuration (`backend/.env`)

| Variable | Default | |
|---|---|---|
| `AGENT_MODEL` | `sonnet` | model alias or full id |
| `DEFAULT_ORIGIN` | `TLV` | when the user doesn't say |
| `CURRENCY` | `ILS` | prices & `max_price` |
| `MAX_SEARCHES_PER_REQUEST` | `8` | search budget |
| `MAX_PARALLEL_SEARCHES` | `4` | concurrency |
| `CACHE_TTL_SECONDS` | `600` | fare cache |
| `AGENT_MAX_TURNS` | `12` | loop cap |
| `AGENT_MAX_BUDGET_USD` | `0.5` | spend cap per request |

---

## Tests

```bash
cd backend && .venv/bin/python -m pytest
```

These cover the ranking (weights, hard filters, soft time window, dedupe), SerpApi response parsing against a fixture, and the full tool flow on mock data: search → rank → present, unknown-id rejection, and the search budget.

---

## Project structure

```
flight-agent/
├── setup.sh · run.sh            one-time setup · start (live or demo)
├── backend/
│   ├── app/
│   │   ├── agent.py             Agent SDK loop, system prompt, event stream, JSONL log, demo mode
│   │   ├── tools.py             search_flights · rank_flights · present_top_options (MCP)
│   │   ├── flights_client.py    SerpApi client, normaliser, TTL cache, mock data
│   │   ├── ranking.py           scoring, filters, dedupe
│   │   ├── models.py            FlightOption / Segment
│   │   ├── server.py            FastAPI: POST /api/search (SSE) + static UI
│   │   ├── config.py            env settings
│   │   └── cli.py               terminal client
│   └── tests/                   pytest + SerpApi fixture
├── frontend/src/
│   ├── App.tsx                  page, input, conversation, results
│   ├── components/              MagicLoader · ResultCard · Trace · Logo
│   ├── progress.ts              events → loader state
│   └── api.ts                   POST + SSE stream reader
└── docs/
    ├── ARCHITECTURE.md          deep dive
    └── architecture.svg         diagram
```

---

## What I'd build next

- **Return legs:** round-trip results show the outbound itinerary and the total price. Return options need a second call per pick (`departure_token`).
- **Price alerts:** save a search, re-run it on a schedule, and notify (Telegram/WhatsApp) when the price drops.
- **Evals:** a set of free-text requests with expected parsed intent, run in CI against prompt changes.
- **Model routing:** a small model for parsing, a larger one only for the final picks.
- **Persistence:** Redis for cache and sessions, so it can scale horizontally.
