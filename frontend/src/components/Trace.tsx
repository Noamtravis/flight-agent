import type { AgentEvent } from "../types";

/** Live view of what the agent is doing — tool calls, parallel searches, ranking. */
export function Trace({ events, running }: { events: AgentEvent[]; running: boolean }) {
  const finished = new Set(
    events.flatMap((e) => (e.type === "search_done" || e.type === "search_failed" ? [e.label] : [])),
  );

  const rows = events.flatMap((e, i) => {
    switch (e.type) {
      case "tool_call":
        return [<li key={i} className="tool">⚙ <code>{e.tool}</code>{toolHint(e)}</li>];
      case "search_started":
        return finished.has(e.label) ? [] : [<li key={i} className="pending"><span className="spin" />{e.label}</li>];
      case "search_done":
        return [<li key={i} className="ok">✓ {e.label} <em>{e.count} options</em></li>];
      case "search_failed":
        return [<li key={i} className="fail">✗ {e.label} <em>{e.error}</em></li>];
      case "ranked":
        return [<li key={i} className="ok">↕ scored {e.candidates} options {weights(e.weights)}</li>];
      case "results":
        return [<li key={i} className="ok">★ presented {e.options.length} picks</li>];
      case "done":
        return [
          <li key={i} className="stats">
            {e.turns} turns · {e.searches} searches · {(e.duration_ms / 1000).toFixed(1)}s
            {e.cost_usd != null && ` · $${e.cost_usd.toFixed(3)}`}
          </li>,
        ];
      case "error":
        return [<li key={i} className="fail">{e.message}</li>];
      default:
        return [];
    }
  });

  return (
    <aside className="trace">
      <h3>Agent trace {running && <span className="live">live</span>}</h3>
      {rows.length ? <ol>{rows}</ol> : <p className="muted">Tool calls and searches will show up here.</p>}
    </aside>
  );
}

function toolHint(e: Extract<AgentEvent, { type: "tool_call" }>) {
  if (e.tool === "search_flights") {
    const n = (e.input.searches as unknown[] | undefined)?.length ?? 0;
    return <em> · {n} parallel searches</em>;
  }
  return null;
}

function weights(w: Record<string, number> | null) {
  if (!w) return null;
  const parts = Object.entries(w).filter(([, v]) => v > 0).map(([k, v]) => `${k} ${v}`);
  return parts.length ? <em>({parts.join(", ")})</em> : null;
}
