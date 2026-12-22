import { stamp } from "@/lib/format";
import type { Audit } from "@/lib/types";

const words = (s: string) => { const t = s.replace(/[._]/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); };
const value = (v: unknown): string => (Array.isArray(v) ? v.join(", ").replace(/_/g, " ") : v == null || v === "None" ? "" : String(v));

export function ActivityTable({ rows }: { rows: Audit[] }) {
  return (
    <table className="grid-table"><thead><tr><th>When</th><th>Who</th><th>What</th><th>Details</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.id}><td className="whitespace-nowrap">{stamp(r.at)}</td><td>{r.user_email}</td><td className="font-semibold whitespace-nowrap">{words(r.action)}</td><td className="text-soft">{Object.entries(r.detail).filter(([, v]) => value(v)).map(([k, v]) => `${k.replace(/_/g, " ")}: ${value(v)}`).join("; ")}</td></tr>)}</tbody></table>
  );
}
