import type { AgentEvent } from "./types";

export type Stage = "thinking" | "searching" | "ranking" | "picking" | "done";

export interface Progress {
  stage: Stage;
  origin: string;
  destination: string;
  searches: { label: string; state: "pending" | "done" | "failed"; count?: number }[];
  candidates: number;
  /** 0..1, for the progress bar */
  ratio: number;
}

/** Derive the loader's state from the raw event stream. */
export function progressFrom(events: AgentEvent[]): Progress {
  let stage: Stage = "thinking";
  let origin = "TLV";
  let destination = "···";
  let candidates = 0;
  const searches = new Map<string, Progress["searches"][number]>();

  for (const e of events) {
    switch (e.type) {
      case "tool_call":
        if (e.tool === "search_flights") {
          stage = "searching";
          const first = (e.input.searches as { origin?: string; destination?: string }[] | undefined)?.[0];
          if (first?.origin) origin = first.origin.split(",")[0];
          if (first?.destination) destination = first.destination.split(",")[0];
        } else if (e.tool === "rank_flights") stage = "ranking";
        else if (e.tool === "present_top_options") stage = "picking";
        break;
      case "search_started":
        searches.set(e.label, { label: e.label, state: "pending" });
        break;
      case "search_done":
        searches.set(e.label, { label: e.label, state: "done", count: e.count });
        candidates += e.count;
        break;
      case "search_failed":
        searches.set(e.label, { label: e.label, state: "failed" });
        break;
      case "results":
      case "done":
        stage = "done";
        break;
    }
  }

  const list = [...searches.values()];
  const finished = list.filter((s) => s.state !== "pending").length;
  const searchRatio = list.length ? finished / list.length : 0;
  const ratio =
    stage === "thinking" ? 0.08
    : stage === "searching" ? 0.15 + 0.6 * searchRatio
    : stage === "ranking" ? 0.82
    : stage === "picking" ? 0.93
    : 1;

  return { stage, origin, destination, searches: list, candidates, ratio };
}

export const STAGE_LINES: Record<Stage, string[]> = {
  thinking: ["Reading your request…", "Turning words into dates…", "Picking the right airports…"],
  searching: ["Scanning live fares…", "Asking every airline nicely…", "Comparing layovers…"],
  ranking: ["Weighing price vs. time…", "Scoring every option…"],
  picking: ["Choosing your top 5…", "Writing why each one made it…"],
  done: ["Done"],
};
