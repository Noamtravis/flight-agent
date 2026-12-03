import type { FlightPick } from "../types";
import { day, dayShift, hm, money, time } from "../format";
import { Sparkle } from "./Logo";

export function ResultCard({ pick, rank }: { pick: FlightPick; rank: number }) {
  const stopsLabel = pick.stops === 0 ? "Direct" : `${pick.stops} stop${pick.stops > 1 ? "s" : ""}`;
  const top = rank === 0;
  return (
    <article className={`card ${top ? "top" : ""}`} style={{ animationDelay: `${rank * 90}ms` }}>
      {top && (
        <div className="burst" aria-hidden>
          {[...Array(6)].map((_, i) => <Sparkle key={i} className={`b b${i}`} size={10 + (i % 2) * 6} />)}
        </div>
      )}

      <header className="card-head">
        <span className="rank">{rank + 1}</span>
        <span className="tag" dir="auto">{pick.headline}</span>
        <div className="price">
          {money(pick.price, pick.currency)}
          <small>{pick.return_date ? "round trip" : "one way"}</small>
        </div>
      </header>

      <div className="route">
        <div className="end">
          <div className="t">{time(pick.departure_time)}</div>
          <div className="code">{pick.origin}</div>
        </div>
        <div className="line">
          <div className="dur">{hm(pick.total_duration_min)}</div>
          <div className="track">
            {pick.layovers.map((l) => <span key={l} className="layover-dot" title={`Layover ${l}`} />)}
          </div>
          <div className={`via ${pick.stops === 0 ? "direct" : ""}`}>
            {pick.stops === 0 ? stopsLabel : `${stopsLabel} · ${pick.layovers.join(", ")}`}
          </div>
        </div>
        <div className="end">
          <div className="t">
            {time(pick.arrival_time)}
            <sup>{dayShift(pick.departure_time, pick.arrival_time)}</sup>
          </div>
          <div className="code">{pick.destination}</div>
        </div>
      </div>

      <div className="meta">
        <span>✈ {day(pick.departure_time)}</span>
        {pick.return_date && <span>↩ {day(pick.return_date)}</span>}
        <span>{pick.airlines.join(" + ")}</span>
      </div>

      <p className="reason" dir="auto"><Sparkle size={12} className="reason-spark" /> {pick.reason}</p>

      <a className="book" href={pick.google_flights_url} target="_blank" rel="noreferrer">
        View on Google Flights <span aria-hidden>→</span>
      </a>
    </article>
  );
}
