"""Terminal client:  python -m app.cli "בנגקוק בפסח, שבוע וחצי, עד 3500"  """

from __future__ import annotations

import asyncio
import sys

from .agent import run_agent


def _hm(minutes: int) -> str:
    return f"{minutes // 60}h{minutes % 60:02d}"


async def main(text: str) -> None:
    async for ev in run_agent([{"role": "user", "content": text}]):
        t = ev["type"]
        if t == "start":
            print(f"▶ request {ev['request_id']}" + ("  [MOCK DATA]" if ev["mock"] else ""))
        elif t == "tool_call":
            print(f"  ⚙ {ev['tool']}")
        elif t == "search_done":
            print(f"    ✓ {ev['label']}: {ev['count']} options")
        elif t == "search_failed":
            print(f"    ✗ {ev['label']}: {ev['error']}")
        elif t == "text":
            print(f"\n{ev['text']}\n")
        elif t == "results":
            print(f"\n{ev['summary']}\n")
            for i, o in enumerate(ev["options"], 1):
                print(f"{i}. [{o['headline']}] {round(o['price'])} {o['currency']} · "
                      f"{', '.join(o['airlines'])} · {o['stops']} stops · {_hm(o['total_duration_min'])}")
                print(f"   {o['departure_time']} → {o['arrival_time']}"
                      + (f" · back {o['return_date']}" if o["return_date"] else ""))
                print(f"   {o['reason']}")
        elif t == "done":
            cost = f"${ev['cost_usd']:.3f}" if ev.get("cost_usd") is not None else "?"
            print(f"\n■ {ev['turns']} turns · {ev['searches']} searches · {ev['duration_ms'] / 1000:.1f}s · {cost}")
        elif t == "error":
            print(f"ERROR: {ev['message']}", file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('usage: python -m app.cli "where and when you want to fly"')
    asyncio.run(main(" ".join(sys.argv[1:])))
