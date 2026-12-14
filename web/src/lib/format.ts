const int = new Intl.NumberFormat("en-US");
const day = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

export const fmtInt = (n: number | null | undefined) => (n == null ? "–" : int.format(n));
export const fmtScore = (n: number | null | undefined) => (n == null ? "–" : n.toFixed(3));
export const fmtPct = (n: number | null | undefined) => (n == null ? "–" : `${Math.round(n * 100)}%`);
export const fmtDay = (iso: string | null | undefined) =>
  iso ? day.format(new Date(`${iso}T00:00:00Z`)) : "–";
export const fmtRange = (a: string | null, b: string | null) =>
  a && b ? `${fmtDay(a)} – ${fmtDay(b)}` : "–";
