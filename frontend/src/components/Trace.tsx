import type { AgentEvent } from "../types";

/** Live timeline of what the agent is doing — tool calls, parallel searches, ranking, cost. */
export function Trace({ events, running }: { events: AgentEvent[]; running: boolean }) {
  const finished = new Set(
    events.flatMap((e) => (e.type === "search_done" || e.type === "search_failed" ? [e.label] : [])),
  );

  const rows = events.flatMap((e, i) => {
    switch (e.type) {
      case "tool_call":
        return [<li key={i} className="tool"><i>⚙</i><code>{e.tool}</code>{toolHint(e)}</li>];
      case "search_started":
        return finished.has(e.label) ? [] : [<li key={i} className="pending"><i><span className="spin" /></i>{e.label}</li>];
      case "search_done":
        return [<li key={i} className="ok"><i>✓</i>{e.label}<em>{e.count} options</em></li>];
      case "search_failed":
        return [<li key={i} className="fail"><i>✗</i>{e.label}<em>{e.error}</em></li>];
      case "ranked":
        return [<li key={i} className="ok"><i>↕</i>scored {e.candidates} options{weights(e.weights)}</li>];
      case "results":
        return [<li key={i} className="star"><i>★</i>presented {e.options.length} picks</li>];
      case "error":
        return [<li key={i} className="fail"><i>!</i>{e.message}</li>];
      default:
        return [];
    }
  });
  const done = events.find((e): e is Extract<AgentEvent, { type: "done" }> => e.type === "done");

  return (
    <aside className="trace">
      <h3>
        Agent trace
        {running && <span className="live"><span /> live</span>}
      </h3>
      {rows.length ? <ol>{rows}</ol> : <p className="muted">Waiting for the first tool call…</p>}
      {done && (
        <dl className="stats">
          <div><dt>turns</dt><dd>{done.turns}</dd></div>
          <div><dt>searches</dt><dd>{done.searches}</dd></div>
          <div><dt>time</dt><dd>{(done.duration_ms / 1000).toFixed(1)}s</dd></div>
          <div><dt>cost</dt><dd>{done.cost_usd != null ? `$${done.cost_usd.toFixed(3)}` : "—"}</dd></div>
        </dl>
      )}
    </aside>
  );
}

function toolHint(e: Extract<AgentEvent, { type: "tool_call" }>) {
  if (e.tool === "search_flights") {
    const n = (e.input.searches as unknown[] | undefined)?.length ?? 0;
    return <em>{n} in parallel</em>;
  }
  return null;
}

function weights(w: Record<string, number> | null) {
  if (!w) return null;
  const parts = Object.entries(w).filter(([, v]) => v > 0).map(([k, v]) => `${k} ${v}`);
  return parts.length ? <em>{parts.join(" · ")}</em> : null;
}
