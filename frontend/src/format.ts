export const hm = (min: number) => `${Math.floor(min / 60)}h ${String(min % 60).padStart(2, "0")}m`;

export const time = (dt: string) => dt.split(" ")[1] ?? dt;

export function day(dt: string) {
  const d = new Date(dt.replace(" ", "T"));
  return isNaN(d.getTime())
    ? dt
    : d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
}

export function money(amount: number, currency: string) {
  try {
    return new Intl.NumberFormat("en-US", { style: "currency", currency, maximumFractionDigits: 0 }).format(amount);
  } catch {
    return `${Math.round(amount)} ${currency}`;
  }
}

/** +1 when the flight lands on a later calendar day. */
export function dayShift(dep: string, arr: string) {
  const a = new Date(dep.split(" ")[0]);
  const b = new Date(arr.split(" ")[0]);
  const diff = Math.round((b.getTime() - a.getTime()) / 86_400_000);
  return diff > 0 ? `+${diff}` : "";
}
