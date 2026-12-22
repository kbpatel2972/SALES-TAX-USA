export const money = (n: number | null | undefined, cents = false) =>
  n == null ? "" : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", minimumFractionDigits: cents ? 2 : 0, maximumFractionDigits: cents ? 2 : 0 }).format(n);
export const count = (n: number | null | undefined) => (n == null ? "" : new Intl.NumberFormat("en-US").format(n));
export const pct = (n: number | string | null | undefined, digits = 3) => (n == null ? "" : `${Number((Number(n) * 100).toFixed(digits))}%`);

/** Dates arrive as plain YYYY-MM-DD and must not shift with the viewer's time zone. */
export function day(iso: string | null | undefined): string {
  if (!iso) return "";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}
export const stamp = (iso: string) => new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });

export function period(start: string, end: string): string {
  const [y1, m1] = start.split("-").map(Number);
  const [y2, m2] = end.split("-").map(Number);
  const mon = (y: number, m: number) => new Date(y, m - 1, 1).toLocaleDateString("en-US", { month: "short" });
  if (y1 === y2 && m1 === m2) return `${mon(y1, m1)} ${y1}`;
  if (y1 === y2 && m1 === 1 && m2 === 12) return String(y1);
  return y1 === y2 ? `${mon(y1, m1)} to ${mon(y2, m2)} ${y1}` : `${mon(y1, m1)} ${y1} to ${mon(y2, m2)} ${y2}`;
}

export function threshold(e: { threshold: number | null; threshold_op?: string; txn_threshold?: number | null; join?: string | null }): string {
  if (!e.threshold) return "None";
  return `${e.threshold_op === "gt" ? "Over " : ""}${money(e.threshold)}${e.txn_threshold ? ` ${e.join === "AND" ? "and" : "or"} ${e.txn_threshold} sales` : ""}`;
}
export const title = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();
export const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
