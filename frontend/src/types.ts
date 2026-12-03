export type Role = "user" | "assistant";
export interface ChatMessage {
  role: Role;
  content: string;
}

export interface Segment {
  airline: string;
  flight_number: string;
  from_airport: string;
  to_airport: string;
  departure: string;
  arrival: string;
  duration_min: number;
}

export interface FlightPick {
  id: string;
  origin: string;
  destination: string;
  outbound_date: string;
  return_date: string | null;
  price: number;
  currency: string;
  total_duration_min: number;
  stops: number;
  airlines: string[];
  segments: Segment[];
  layovers: string[];
  google_flights_url: string;
  is_mock: boolean;
  departure_time: string;
  arrival_time: string;
  headline: string;
  reason: string;
}

export type AgentEvent =
  | { type: "start"; request_id: string; mock: boolean }
  | { type: "text"; text: string }
  | { type: "tool_call"; tool: string; input: Record<string, unknown> }
  | { type: "search_started"; label: string }
  | { type: "search_done"; label: string; count: number }
  | { type: "search_failed"; label: string; error: string }
  | { type: "ranked"; candidates: number; weights: Record<string, number> | null }
  | { type: "results"; summary: string; options: FlightPick[] }
  | { type: "done"; ok: boolean; cost_usd: number | null; duration_ms: number; turns: number; searches: number }
  | { type: "error"; message: string };
