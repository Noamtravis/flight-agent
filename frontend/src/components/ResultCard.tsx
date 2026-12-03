import type { FlightPick } from "../types";
import { day, dayShift, hm, money, time } from "../format";

export function ResultCard({ pick, rank }: { pick: FlightPick; rank: number }) {
  const stopsLabel = pick.stops === 0 ? "Direct" : `${pick.stops} stop${pick.stops > 1 ? "s" : ""}`;
  return (
    <article className="card" style={{ animationDelay: `${rank * 70}ms` }}>
      <div className="card-top">
        <span className="rank">{rank + 1}</span>
        <span className="headline" dir="auto">{pick.headline}</span>
        <span className="price">{money(pick.price, pick.currency)}</span>
      </div>

      <div className="route">
        <div className="end">
          <div className="t">{time(pick.departure_time)}</div>
          <div className="code">{pick.origin}</div>
        </div>
        <div className="line">
          <div className="dur">{hm(pick.total_duration_min)}</div>
          <div className="track">
            {pick.layovers.map((l) => (
              <span key={l} className="layover-dot" title={`Layover ${l}`} />
            ))}
          </div>
          <div className="via">{pick.stops === 0 ? stopsLabel : `${stopsLabel} · ${pick.layovers.join(", ")}`}</div>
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
        <span>{day(pick.departure_time)}</span>
        {pick.return_date && <span>Return {day(pick.return_date)}</span>}
        <span>{pick.airlines.join(" + ")}</span>
      </div>

      <p className="reason" dir="auto">{pick.reason}</p>

      <a className="book" href={pick.google_flights_url} target="_blank" rel="noreferrer">
        Open in Google Flights ↗
      </a>
    </article>
  );
}
