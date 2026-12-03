# ✈ Flight Agent

Describe a trip in plain language — Hebrew or English — and an AI agent searches **live flight prices**, scores every option, and returns the **5 best**, each with a one-line reason.

> *"בנגקוק בפסח, שבוע וחצי, עד 4000 ש״ח, מקסימום עצירה אחת"*
> *"London for a long weekend end of January, cheapest possible"*

Built with the **Claude Agent SDK** (Python), custom tools over an **in-process MCP server**, **FastAPI** with Server-Sent Events, and a **React** UI that shows the agent's work live.

![screenshot](docs/screenshot.png)

---

## How it works

```mermaid
flowchart LR
    UI[React UI] -- POST /api/search --> API[FastAPI]
    API -- SSE stream of events --> UI
    API --> AG[Claude agent<br/>Agent SDK loop]
    AG -- tool calls --> MCP[In-process MCP server]
    subgraph MCP[In-process MCP server — tools]
        S[search_flights<br/>parallel, budgeted, cached]
        R[rank_flights<br/>deterministic scoring]
        P[present_top_options<br/>structured final output]
    end
    S --> G[(SerpApi<br/>Google Flights)]
    AG -. every event .-> L[(logs/*.jsonl)]
```

1. **Understand** — the model turns free text into a plan: origin (default `TLV`), destination airports, concrete dates from fuzzy phrases ("around Passover", "mid-March"), budget, stops, time-of-day, priorities. It asks a question only if the destination or period is missing.
2. **Search** — one `search_flights` call with *all* date combinations; the tool runs them **in parallel** (semaphore-limited), dedupes, caches, and stores every option in the request's session.
3. **Rank** — the model chooses **weights** that reflect what the user said (price / duration / stops / departure time) plus hard filters; `rank_flights` does the math in plain Python.
4. **Present** — `present_top_options` takes ids + a short reason for each pick and pushes a structured `results` event to the UI.

## Design decisions (and why)

| Decision | Why |
|---|---|
| **Model picks weights, code computes scores** | LLMs are good at judging intent ("no red-eyes" → departure-time weight), bad at reliable arithmetic over 50 options. Deterministic ranking is testable and explainable (each pick carries a score breakdown). |
| **Final answer via a tool (`present_top_options`)** | Gives a typed, validated output (ids must exist → no hallucinated flights) instead of parsing free text. |
| **Parallel tool call instead of sub-agents** | Searching N date pairs is I/O, not reasoning. `asyncio.gather` is faster and far cheaper than spawning sub-agents. Sub-agents would make sense if each branch needed its own reasoning (e.g. "research visa rules + weather + flights" per destination). |
| **Compact tool output** | Tools return only the cheapest 8 per search, with short fields, so the context stays small. Full data stays server-side in the session store. |
| **Per-request MCP server** | Tools are closures over a `Session` object (found options, search budget, event queue) — no global state, safe for concurrent users. |
| **Least privilege** | `tools=[]` removes all built-in tools (no Bash/files); `allowed_tools` approves only ours; `permission_mode="dontAsk"` denies anything else; `setting_sources=[]` ignores local config. |
| **Guardrails on cost** | Search budget per request, parallelism limit, TTL cache, `max_turns`, `max_budget_usd`. |
| **Observability** | Every event (tool calls, each search, ranking, cost, turns) is streamed to the UI *and* written to `backend/logs/<request>.jsonl`. |
| **SerpApi (Google Flights) for data** | Real, live prices with a self-serve free tier. Amadeus Self-Service was shut down in July 2026; Duffel's test mode returns sandbox data. |

## Run it

**Requirements:** Python 3.10+, Node 18+.

**Quick start (macOS/Linux):**
```bash
./setup.sh      # venv + deps + UI build, then asks for Claude login and (optional) SerpApi key
./run.sh        # http://localhost:8000   ·   ./run.sh demo  → offline demo, no keys
```

**Manual setup:**

```bash
# 1. backend
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # fill CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY (+ SERPAPI_KEY for live prices)
uvicorn app.server:app --reload --port 8000

# 2. frontend (second terminal)
cd frontend
npm install
npm run dev                 # http://localhost:5173
```

Or one process: `cd frontend && npm run build`, then the backend serves the UI at http://localhost:8000.

**CLI:**
```bash
cd backend
python -m app.cli "Athens long weekend in April, no night flights"
```

### Modes

| Mode | Env | Needs |
|---|---|---|
| Live | `SERPAPI_KEY=...` | Anthropic key + SerpApi key |
| Mock flights | no `SERPAPI_KEY` (or `MOCK_FLIGHTS=1`) | Anthropic key — real agent, fake but deterministic flights |
| Demo | `DEMO_MODE=1` | nothing — scripted run through the real tools, no LLM (offline fallback) |

### Keys
- **Claude:** either your Claude subscription — run `claude setup-token` and put the token in `CLAUDE_CODE_OAUTH_TOKEN` (leave `ANTHROPIC_API_KEY` empty) — or an API key from [platform.claude.com](https://platform.claude.com) → Settings → API keys. A subscription token is fine for running it yourself; anything offered to other users should use an API key.
- **SerpApi:** [serpapi.com](https://serpapi.com) → sign up → API key (free plan is enough for a demo).

## Tests

```bash
cd backend && pytest
```
Covers ranking (weights, hard filters, soft time window, dedupe), SerpApi response parsing, and the full tool flow on mock data (search → rank → present, unknown-id rejection, search budget).

## Project structure

```
backend/app/
  agent.py           Agent SDK loop, system prompt, event stream, JSONL log, demo mode
  tools.py           search_flights / rank_flights / present_top_options (MCP server)
  flights_client.py  SerpApi client, response normaliser, TTL cache, mock data
  ranking.py         deterministic scoring + filters + dedupe
  server.py          FastAPI: POST /api/search (SSE), serves built UI
  cli.py             terminal client
frontend/src/
  App.tsx            input, conversation, results
  components/        ResultCard, Trace (live agent timeline)
  api.ts             fetch + SSE stream reader
```

## What I'd do next

- **Return legs:** round-trip results show the outbound itinerary + total price; fetching return options needs a second call per pick (`departure_token`).
- **Price tracking:** store a search, re-run it on a schedule, alert (Telegram/WhatsApp) when the price drops.
- **Evals:** a set of free-text requests with expected parsed intent (dates, airports, filters) to catch prompt regressions.
- **Model routing:** a small model for parsing, a larger one only for the final picks.
- **Persistence:** Redis for cache + sessions instead of in-memory.
