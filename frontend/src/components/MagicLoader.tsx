import { useEffect, useState } from "react";
import type { AgentEvent } from "../types";
import { progressFrom, STAGE_LINES } from "../progress";
import { Sparkle } from "./Logo";

const STEPS = [
  { key: "thinking", label: "Understand" },
  { key: "searching", label: "Search" },
  { key: "ranking", label: "Rank" },
  { key: "picking", label: "Pick" },
] as const;

/** The "magic" loading scene: a plane flies the arc between origin and
 *  destination while the agent's real progress drives the copy and the bar. */
export function MagicLoader({ events }: { events: AgentEvent[] }) {
  const p = progressFrom(events);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 1800);
    return () => clearInterval(id);
  }, []);

  const lines = STAGE_LINES[p.stage];
  const line = lines[tick % lines.length];
  const activeIdx = STEPS.findIndex((s) => s.key === p.stage);

  return (
    <div className="loader">
      <div className="scene">
        <Cloud className="cloud c1" />
        <Cloud className="cloud c2" />
        <Cloud className="cloud c3" />
        {[...Array(7)].map((_, i) => (
          <Sparkle key={i} className={`twinkle t${i}`} size={8 + (i % 3) * 5} />
        ))}

        <svg className="arc" viewBox="0 0 600 210" aria-hidden>
          <defs>
            <linearGradient id="arc-g" x1="0" x2="1">
              <stop offset="0" stopColor="#2E6BFF" />
              <stop offset="1" stopColor="#FF5FA8" />
            </linearGradient>
            <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="4" result="b" />
              <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
          </defs>
          <path d={ARC} fill="none" stroke="rgba(255,255,255,.22)" strokeWidth="2.5" strokeDasharray="1 9" strokeLinecap="round" />
          <path className="arc-trail" d={ARC} fill="none" stroke="url(#arc-g)" strokeWidth="3.5" strokeLinecap="round" pathLength={1} filter="url(#glow)" />

          {/* plane follows the arc; the icon points right so rotate="auto" aligns it */}
          <g filter="url(#glow)">
            <g transform="translate(-15 -15)">
              <path transform="rotate(90 15 15) scale(1.25)" fill="#fff"
                d="M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5z" />
            </g>
            <animateMotion dur="3.4s" repeatCount="indefinite" rotate="auto" path={ARC} keyPoints="0;1" keyTimes="0;1" calcMode="spline" keySplines="0.45 0 0.55 1" />
          </g>

          <Pin x={40} code={p.origin} />
          <Pin x={560} code={p.destination} />
        </svg>
      </div>

      <p className="loader-line" key={line}>{line}</p>

      <div className="bar"><div className="bar-fill" style={{ width: `${Math.round(p.ratio * 100)}%` }} /></div>

      <ol className="steps">
        {STEPS.map((s, i) => (
          <li key={s.key} className={i < activeIdx ? "done" : i === activeIdx ? "active" : ""}>
            <span className="dot">{i < activeIdx ? "✓" : i + 1}</span>
            {s.label}
          </li>
        ))}
      </ol>

      {p.searches.length > 0 && (
        <div className="orbs" title="Parallel searches">
          {p.searches.map((s) => (
            <span key={s.label} className={`orb ${s.state}`} title={`${s.label}${s.count != null ? ` · ${s.count} options` : ""}`} />
          ))}
          <em>
            {p.searches.filter((s) => s.state !== "pending").length}/{p.searches.length} searches
            {p.candidates > 0 && ` · ${p.candidates} options found`}
          </em>
        </div>
      )}
    </div>
  );
}

const ARC = "M40 175 Q300 -45 560 175";

function Pin({ x, code }: { x: number; code: string }) {
  return (
    <g transform={`translate(${x} 175)`}>
      <circle r="14" fill="rgba(255,95,168,.18)" className="pin-pulse" />
      <circle r="6" fill="#fff" />
      <text y="32" textAnchor="middle" className="pin-code">{code}</text>
    </g>
  );
}

function Cloud({ className }: { className: string }) {
  return (
    <svg className={className} viewBox="0 0 120 60" aria-hidden>
      <path
        fill="currentColor"
        d="M30 55 H95 a20 20 0 0 0 0 -40 a28 28 0 0 0 -52 -2 a22 22 0 0 0 -13 42 z"
      />
    </svg>
  );
}
