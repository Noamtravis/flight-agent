import { useRef, useState } from "react";
import { streamSearch } from "./api";
import { ResultCard } from "./components/ResultCard";
import { Trace } from "./components/Trace";
import type { AgentEvent, ChatMessage, FlightPick } from "./types";

const EXAMPLES = [
  "בנגקוק בפסח, שבוע וחצי, עד 4000 ש״ח, מקסימום עצירה אחת",
  "London for a long weekend end of January, cheapest possible",
  "רומא לזוג, 5 לילות במרץ, טיסה בבוקר",
];

export default function App() {
  const [input, setInput] = useState("");
  const [history, setHistory] = useState<ChatMessage[]>([]);
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [picks, setPicks] = useState<FlightPick[]>([]);
  const [summary, setSummary] = useState("");
  const [running, setRunning] = useState(false);
  const [mock, setMock] = useState<boolean | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  async function send(text: string) {
    const content = text.trim();
    if (!content || running) return;

    // A clarifying question from the agent continues the same conversation;
    // otherwise every request starts fresh.
    const lastWasQuestion = history.at(-1)?.role === "assistant" && picks.length === 0;
    const messages: ChatMessage[] = [...(lastWasQuestion ? history : []), { role: "user", content }];

    setHistory(messages);
    setEvents([]);
    setPicks([]);
    setSummary("");
    setInput("");
    setRunning(true);

    const ctrl = new AbortController();
    abortRef.current = ctrl;
    let assistantText = "";

    try {
      await streamSearch(
        messages,
        (e) => {
          setEvents((prev) => [...prev, e]);
          if (e.type === "start") setMock(e.mock);
          if (e.type === "text") assistantText += (assistantText ? "\n" : "") + e.text;
          if (e.type === "results") {
            setPicks(e.options);
            setSummary(e.summary);
          }
        },
        ctrl.signal,
      );
    } catch (err) {
      if (!ctrl.signal.aborted) setEvents((prev) => [...prev, { type: "error", message: String(err) }]);
    } finally {
      if (assistantText) setHistory((h) => [...h, { role: "assistant", content: assistantText }]);
      setRunning(false);
    }
  }

  const agentReplies = history.filter((m) => m.role === "assistant");

  return (
    <div className="app">
      <header>
        <div className="brand">
          <span className="logo">✈</span>
          <div>
            <h1>Flight Agent</h1>
            <p>Tell it where and when. It searches live prices and picks the best 5.</p>
          </div>
        </div>
        {mock !== null && <span className={`badge ${mock ? "mock" : "live"}`}>{mock ? "mock data" : "live prices"}</span>}
      </header>

      <form
        className="ask"
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
      >
        <textarea
          dir="auto"
          rows={2}
          value={input}
          placeholder="לאן ומתי? למשל: אתונה לסופ״ש ארוך באפריל, בלי טיסות לילה"
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send(input);
            }
          }}
        />
        {running ? (
          <button type="button" className="stop" onClick={() => abortRef.current?.abort()}>Stop</button>
        ) : (
          <button type="submit" disabled={!input.trim()}>Search</button>
        )}
      </form>

      {history.length === 0 && (
        <div className="examples">
          {EXAMPLES.map((ex) => (
            <button key={ex} dir="auto" onClick={() => send(ex)}>{ex}</button>
          ))}
        </div>
      )}

      <main>
        <section className="results">
          {history[0] && <p className="you" dir="auto">“{history.findLast((m) => m.role === "user")?.content}”</p>}

          {agentReplies.length > 0 && picks.length === 0 && !running && (
            <div className="bubble" dir="auto">{agentReplies.at(-1)!.content}</div>
          )}

          {running && picks.length === 0 && <div className="skeletons">{[0, 1, 2].map((i) => <div key={i} className="skeleton" />)}</div>}

          {summary && <p className="summary" dir="auto">{summary}</p>}
          <div className="cards">
            {picks.map((p, i) => <ResultCard key={p.id} pick={p} rank={i} />)}
          </div>
        </section>

        {history.length > 0 && <Trace events={events} running={running} />}
      </main>
    </div>
  );
}
