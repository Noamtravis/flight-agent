import { useRef, useState } from "react";
import { streamSearch } from "./api";
import { Logo, Sparkle } from "./components/Logo";
import { MagicLoader } from "./components/MagicLoader";
import { ResultCard } from "./components/ResultCard";
import { Trace } from "./components/Trace";
import type { AgentEvent, ChatMessage, FlightPick } from "./types";

const EXAMPLES = [
  "בנגקוק בפסח, שבוע וחצי, עד 4000 ש״ח, מקסימום עצירה אחת",
  "London long weekend end of January, cheapest possible",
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

  const started = history.length > 0;
  const lastUser = history.findLast((m) => m.role === "user")?.content;
  const lastAgent = history.at(-1)?.role === "assistant" ? history.at(-1)!.content : "";
  const error = events.find((e): e is Extract<AgentEvent, { type: "error" }> => e.type === "error");

  return (
    <div className={`page ${started ? "started" : ""}`}>
      <Backdrop />

      <nav className="nav">
        <div className="brand">
          <Logo size={34} />
          <span>Flight&nbsp;Agent</span>
        </div>
        {mock !== null && (
          <span className={`status ${mock ? "mock" : "live"}`}>
            <span className="status-dot" />
            {mock ? "Mock data" : "Live prices"}
          </span>
        )}
      </nav>

      <header className="hero">
        <p className="eyebrow"><Sparkle size={12} /> AI flight agent</p>
        <h1>
          Where to <span className="grad">next?</span>
        </h1>
        <p className="sub">Say it like you'd tell a friend. The agent searches live fares, weighs every option, and hands you the best five.</p>

        <form
          className="ask"
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
        >
          <textarea
            dir="auto"
            rows={1}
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
            <button type="button" className="btn ghost" onClick={() => abortRef.current?.abort()}>Stop</button>
          ) : (
            <button type="submit" className="btn" disabled={!input.trim()}>
              Find flights <Sparkle size={12} />
            </button>
          )}
        </form>

        {!started && (
          <div className="examples">
            {EXAMPLES.map((ex) => (
              <button key={ex} dir="auto" onClick={() => send(ex)}>{ex}</button>
            ))}
          </div>
        )}
      </header>

      {started && (
        <main className="board">
          <section className="results">
            {lastUser && <p className="you" dir="auto">“{lastUser}”</p>}

            {running && picks.length === 0 && <MagicLoader events={events} />}

            {!running && lastAgent && picks.length === 0 && (
              <div className="bubble" dir="auto">
                <Logo size={26} />
                <p>{lastAgent}</p>
              </div>
            )}

            {!running && error && picks.length === 0 && (
              <div className="bubble error" dir="auto"><p>{error.message}</p></div>
            )}

            {summary && <p className="summary" dir="auto">{summary}</p>}
            <div className="cards">
              {picks.map((p, i) => <ResultCard key={p.id} pick={p} rank={i} />)}
            </div>
          </section>

          <Trace events={events} running={running} />
        </main>
      )}

      <footer className="foot">
        Built with the Claude Agent SDK · prices via Google Flights
      </footer>
    </div>
  );
}

/** Soft animated gradient blobs + a few floating sparkles behind everything. */
function Backdrop() {
  return (
    <div className="backdrop" aria-hidden>
      <div className="blob b1" />
      <div className="blob b2" />
      <div className="blob b3" />
      <div className="grid" />
      {[...Array(10)].map((_, i) => (
        <Sparkle key={i} className={`float f${i}`} size={6 + (i % 4) * 3} />
      ))}
    </div>
  );
}
