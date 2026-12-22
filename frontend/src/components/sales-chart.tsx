"use client";
import { useState } from "react";
import { money, period } from "@/lib/format";
import type { Sales } from "@/lib/types";
import { Button, cx } from "./ui";

/** Gross sales for each reporting period. Hover, focus or tap a column for its figures; the table holds the same numbers. */
export function SalesChart({ sales }: { sales: Sales[] }) {
  const [table, setTable] = useState(false);
  const [at, setAt] = useState<number | null>(null);
  const top = Math.max(...sales.map((s) => s.gross_sales), 1);
  const step = 10 ** Math.floor(Math.log10(top));
  const max = [1, 2, 5, 10].map((k) => k * step).find((v) => v >= top)!;
  const shown = at === null ? sales.length - 1 : at;
  const s = sales[shown];
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <p className="text-sm" aria-live="polite"><b className="font-semibold">{period(s.period_start, s.period_end)}</b>: {money(s.gross_sales)} gross, {money(s.taxable_sales)} taxable, {money(s.marketplace_sales)} through marketplaces, {s.transactions.toLocaleString("en-US")} transactions</p>
        <Button small kind="quiet" onClick={() => setTable(!table)}>{table ? "Show chart" : "Show table"}</Button>
      </div>
      {table ? (
        <div className="overflow-x-auto"><table className="grid-table"><thead><tr><th>Period</th><th className="num">Gross</th><th className="num">Taxable</th><th className="num">Marketplace</th><th className="num">Transactions</th></tr></thead>
          <tbody>{[...sales].reverse().map((r) => <tr key={r.id}><td>{period(r.period_start, r.period_end)}</td><td className="num">{money(r.gross_sales)}</td><td className="num">{money(r.taxable_sales)}</td><td className="num">{money(r.marketplace_sales)}</td><td className="num">{r.transactions.toLocaleString("en-US")}</td></tr>)}</tbody></table></div>
      ) : (
        <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-2">
          <div className="flex h-44 flex-col justify-between text-right text-xs text-soft tabular-nums" aria-hidden><span className="-mt-2">{money(max)}</span><span>{money(max / 2)}</span><span className="-mb-2">$0</span></div>
          <div className="relative h-44 border-b border-line" onMouseLeave={() => setAt(null)}>
            <div className="absolute inset-x-0 top-0 border-t border-line" /><div className="absolute inset-x-0 top-1/2 border-t border-line" />
            <div className="absolute inset-0 flex items-end">
              {sales.map((r, i) => (
                <button key={r.id} type="button" onMouseEnter={() => setAt(i)} onFocus={() => setAt(i)} onClick={() => setAt(i)} aria-label={`${period(r.period_start, r.period_end)}: ${money(r.gross_sales)}`} className="flex h-full min-w-0 flex-1 items-end justify-center px-px">
                  <span className={cx("block w-full max-w-6 rounded-t", shown === i ? "bg-brand" : "bg-brand/45")} style={{ height: `${(r.gross_sales / max) * 100}%` }} />
                </button>))}
            </div>
          </div>
          <span /><div className="flex justify-between pt-1 text-xs text-soft"><span>{period(sales[0].period_start, sales[0].period_end)}</span><span>{period(sales.at(-1)!.period_start, sales.at(-1)!.period_end)}</span></div>
        </div>)}
    </div>
  );
}
