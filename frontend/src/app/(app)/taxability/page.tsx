"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Notice, Options, Page, Panel, Ready, SourceLine, cx } from "@/components/ui";
import { useApi, useReference } from "@/lib/api";
import { day, pct } from "@/lib/format";
import type { Rule } from "@/lib/types";

const LOOK: Record<string, [string, string]> = { YES: ["Taxable", "bg-serious-tint text-serious-ink"], NO: ["Not taxable", "bg-good-tint text-good-ink"], CONDITIONAL: ["Conditional", "bg-warn-tint text-warn-ink"] };
const Treatment = ({ value }: { value: Record<string, unknown> }) => { const [t, c] = LOOK[value.treatment as string] ?? ["Unknown", ""]; return <span className={cx("inline-block rounded px-1.5 py-0.5 text-[13px] font-semibold whitespace-nowrap", c)}>{t}</span>; };

function Taxability() {
  const ref = useReference();
  const [state, setState] = useState(useSearchParams().get("state") ?? "");
  const [category, setCategory] = useState("saas");
  const rules = useApi<Rule[]>(`/rules?category=TAXABILITY${state ? `&state=${state}` : ""}`);
  return (
    <Page title="Taxability" lead="How each state treats a product or service. Conditional means the answer depends on the facts in the note.">
      <div className="mb-4 flex flex-wrap gap-3">
        <select aria-label="State" className="field w-auto" value={state} onChange={(e) => setState(e.target.value)}><Options from={ref?.states ?? {}} blank="All states" /></select>
        {!state && <select aria-label="Category" className="field w-auto" value={category} onChange={(e) => setCategory(e.target.value)}><Options from={ref?.categories ?? {}} /></select>}
      </div>
      <Notice className="mb-4">Bundles and mixed sales: when taxable and exempt items are sold for one price, many states tax the whole price. State the items separately on the invoice where you can, and check the state&apos;s bundling rule.</Notice>
      <Panel flush><Ready of={rules}>{(all) => (
        <table className="grid-table"><thead><tr><th>{state ? "Category" : "State"}</th><th>Treatment</th><th className="num">Special state rate</th><th>Conditions, dates and source</th></tr></thead>
          <tbody>{all.filter((r) => state || r.key === category).map((r) => <tr key={r.id}><td className="font-semibold">{state ? ref?.categories[r.key] : ref?.states[r.state]}</td><td><Treatment value={r.value} /></td><td className="num">{r.value.state_rate != null ? pct(r.value.state_rate as string) : ""}</td>
            <td className="min-w-80"><SourceLine rule={r} />{r.next && <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-sm"><b>From {day(r.next.effective_from)}:</b> <Treatment value={r.next.value} /> {r.next.notes}</p>}</td></tr>)}</tbody></table>)}</Ready></Panel>
    </Page>
  );
}
export default function TaxabilityPage() { return <Suspense><Taxability /></Suspense>; }
