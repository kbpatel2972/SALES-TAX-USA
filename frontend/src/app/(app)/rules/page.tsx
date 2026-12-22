"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { RuleForm } from "@/components/rule-form";
import { useUser } from "@/components/shell";
import { Button, ConfidenceTag, Dialog, Empty, Field, Notice, Official, Options, Page, Panel, Ready, SourceLine, useSubmit } from "@/components/ui";
import { api, useApi, useReference } from "@/lib/api";
import { count, day, money, pct } from "@/lib/format";
import type { Reference, Rule } from "@/lib/types";

const NAMES: Record<string, string> = { ECONOMIC_NEXUS: "Economic nexus", PHYSICAL_NEXUS: "Physical nexus", STATE_RATE: "State rates", SOURCING: "Sourcing", TAXABILITY: "Taxability", FILING: "Filing", PENALTY: "Penalties", AUTHORITY: "Tax authorities" };

function describe(category: string, v: Record<string, unknown>, ref?: Reference): string {
  switch (category) {
    case "ECONOMIC_NEXUS": {
      const test = `${v.sales_op === "gt" ? "Over" : "At least"} ${money(v.sales as number)}${v.txns ? ` ${v.join === "AND" ? "and" : "or"} ${v.txns_op === "gt" ? "over" : "at least"} ${v.txns} transactions` : ""}`;
      const basis = { GROSS: "gross sales", RETAIL: "retail sales", TAXABLE: "taxable sales" }[v.basis as string];
      return `${test}. ${ref?.periods[v.period as string] ?? v.period}. Based on ${basis}${v.goods_only ? " of goods" : ""}; marketplace sales ${v.marketplace === "INCLUDE" ? "counted" : "left out"}.`;
    }
    case "STATE_RATE": return v.has_tax ? `${pct(v.rate as string)}${v.uniform ? ", no general local tax" : ", plus local tax"}` : "No general sales tax";
    case "SOURCING": return `Within the state: ${String(v.intrastate).toLowerCase()}. From outside: ${String(v.interstate).toLowerCase()}.`;
    case "TAXABILITY": return `${{ YES: "Taxable", NO: "Not taxable", CONDITIONAL: "Conditional" }[v.treatment as string]}${v.state_rate ? `, special rate ${pct(v.state_rate as string)}` : ""}`;
    case "FILING": { const d = (x: unknown) => (x === "LAST" ? "last day" : `day ${x}`); return `Monthly: ${d(v.day)} of the next month. Quarterly: ${d(v.quarterly_day)}. Annual: ${Array.isArray(v.annual) ? new Date(2025, v.annual[0] - 1, v.annual[1]).toLocaleDateString("en-US", { month: "long", day: "numeric" }) : "not confirmed"}. Zero return: ${{ YES: "required", NO: "not required", CONFIRM: "not confirmed" }[v.zero_return as string]}.`; }
    case "PENALTY": return `Filing: ${v.late_filing}. Payment: ${v.late_payment}. Interest: ${v.interest}.`;
    case "AUTHORITY": return String(v.name ?? "UNVERIFIED");
    default: return `${{ ESTABLISHED: "Creates nexus", REVIEW: "Needs review", NONE: "No nexus" }[v.result as string]}. ${v.implication}`;
  }
}

function HistoryDialog({ rule, onClose }: { rule: Rule; onClose: () => void }) {
  const ref = useReference();
  const list = useApi<Rule[]>(`/rules?category=${rule.category}&state=${rule.state}&history=true`);
  return (
    <Dialog wide title={`${ref?.states[rule.state] ?? rule.state}: ${NAMES[rule.category].toLowerCase()} versions`} onClose={onClose}>
      <Ready of={list}>{(rows) => <ul className="divide-y divide-line">{rows.filter((r) => r.key === rule.key).map((r) => <li key={r.id} className="py-3 first:pt-0"><p className="font-semibold">Version {r.version}{r.superseded_by && " (corrected by a later version)"}</p><p className="my-1">{describe(r.category, r.value, ref)}</p><SourceLine rule={r} /><p className="text-sm text-soft">Added {day(r.created_at)} by {r.created_by === "seed" ? "the starting library" : r.created_by}.</p></li>)}</ul>}</Ready>
    </Dialog>
  );
}

interface Coverage { categories: Record<string, { VERIFIED: number; SECONDARY: number; UNVERIFIED: number; signed_off: number }>; local_rates: number; rate_files: { id: number; state: string; name: string; url: string; rates: number; ranges: number; loaded_at: string }[]; last_verified: string | null }

function LocalRates({ total, files, onDone }: { total: number; files: Coverage["rate_files"]; onDone: () => void }) {
  const [result, setResult] = useState<{ saved: number; rejected: number; errors: { row: number; message: string }[] } | null>(null);
  const { busy, error, onSubmit } = useSubmit(async (form) => { setResult(await api("/local-rates/import", { body: new FormData(form) })); form.reset(); onDone(); });
  return (
    <Panel title="Local rates" note={`${count(total)} local rates are loaded, from official files for ${files.length} states. Any address without one shows the state rate only, with a warning.`}>
      {files.length > 0 ? <details className="mb-5"><summary className="cursor-pointer font-semibold">Official files loaded</summary><table className="grid-table mt-2"><thead><tr><th>State</th><th>File</th><th className="num">Rates</th><th className="num">ZIP ranges</th><th>Loaded</th></tr></thead><tbody>{files.map((f) => <tr key={f.id}><td>{f.state}</td><td><Official href={f.url}>{f.name}</Official></td><td className="num">{count(f.rates)}</td><td className="num">{f.ranges ? count(f.ranges) : ""}</td><td className="whitespace-nowrap">{day(f.loaded_at.slice(0, 10))}</td></tr>)}</tbody></table></details>
        : <Notice tone="warn" className="mb-5">The official files have not been loaded yet. The setup guide gives the command.</Notice>}
      <p className="mb-3 text-sm text-soft">States change rates each quarter. Load the official files again before each quarter starts. Use the form below for states without one.</p>
      <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-3"><Field label="CSV file" required className="min-w-60 flex-1" hint="Columns: state, zip, city, kind, jurisdiction, code, rate_percent, effective_from, effective_to, source_url, confidence. A newer rate closes the older one."><input type="file" name="file" accept=".csv" /></Field><Button type="submit" busy={busy}>Load rates</Button></form>
      {error && <Notice tone="bad" className="mt-3">{error}</Notice>}
      {result && <Notice tone={result.rejected ? "warn" : "good"} className="mt-3">{result.saved} saved, {result.rejected} rejected.{result.errors.length > 0 && <ul>{result.errors.slice(0, 20).map((e) => <li key={e.row}>Row {e.row}: {e.message}</li>)}</ul>}</Notice>}
    </Panel>
  );
}

function Rules() {
  const params = useSearchParams();
  const ref = useReference();
  const admin = useUser().role === "admin";
  const [category, setCategory] = useState(params.get("category") ?? "ECONOMIC_NEXUS");
  const [state, setState] = useState(params.get("state") ?? "");
  const [open, setOpen] = useState<{ rule: Rule; mode: "edit" | "history" } | null>(null);
  const keyed = category === "TAXABILITY" || category === "PHYSICAL_NEXUS";
  const [key, setKey] = useState("");
  const keys = category === "TAXABILITY" ? ref?.categories : ref?.presence_kinds;
  const chosen = keyed ? (keys && key in keys ? key : Object.keys(keys ?? {})[0]) : "";
  const rules = useApi<Rule[]>(`/rules?category=${category}${state ? `&state=${state}` : ""}`);
  const coverage = useApi<Coverage>("/rules/coverage");
  const reload = () => { void rules.reload(); void coverage.reload(); };
  return (
    <Page title="Rule library" lead="Every rule keeps its source, dates and past versions. Updates are made by an administrator: there is no live feed from the states.">
      <div className="space-y-5">
        <Panel flush title="How much is confirmed" note={coverage.data?.last_verified ? `Last checked against official pages on ${day(coverage.data.last_verified)}.` : undefined}>
          <Ready of={coverage}>{(c) => <table className="grid-table"><thead><tr><th>Rules</th><th className="num">Confirmed</th><th className="num">Secondary source</th><th className="num">UNVERIFIED</th><th className="num">Signed off</th></tr></thead><tbody>{Object.entries(c.categories).map(([k, v]) => <tr key={k}><td><button type="button" className="link font-semibold" onClick={() => setCategory(k)}>{NAMES[k]}</button></td><td className="num">{count(v.VERIFIED)}</td><td className="num">{count(v.SECONDARY)}</td><td className="num">{count(v.UNVERIFIED)}</td><td className="num">{count(v.signed_off)}</td></tr>)}</tbody></table>}</Ready>
        </Panel>
        <Panel flush title={NAMES[category]} actions={<>
          <select aria-label="Rule type" className="field w-auto" value={category} onChange={(e) => setCategory(e.target.value)}><Options from={NAMES} /></select>
          {keyed && !state && <select aria-label="Item" className="field w-auto" value={chosen} onChange={(e) => setKey(e.target.value)}><Options from={keys ?? {}} /></select>}
          <select aria-label="State" className="field w-auto" value={state} onChange={(e) => setState(e.target.value)}><Options from={ref?.states ?? {}} blank="All states" /></select></>}>
          <Ready of={rules}>{(all) => { const rows = all.filter((r) => !keyed || state || r.key === chosen); return rows.length ? (
            <table className="grid-table"><thead><tr><th>State</th><th>Rule in force today</th><th>Source</th><th /></tr></thead><tbody>{rows.map((r) => (
              <tr key={r.id}><td className="font-semibold">{ref?.states[r.state] ?? r.state}{state && r.key && <span className="block font-normal text-soft">{keys?.[r.key]}</span>}</td><td className="min-w-72 max-w-xl">{describe(category, r.value, ref)}{r.notes && <span className="mt-1 block text-soft">{r.notes}</span>}{r.next && <span className="mt-1 block font-semibold">Changes on {day(r.next.effective_from)}: {describe(category, r.next.value, ref)}</span>}</td>
                <td className="min-w-48"><ConfidenceTag level={r.confidence} />{r.source_url && <a className="link mt-1 block" href={r.source_url} target="_blank" rel="noreferrer">{r.source_name ?? "Source"}</a>}<span className="block text-soft">Version {r.version}, from {day(r.effective_from)}. {r.signed_off_by ? `Signed off by ${r.signed_off_by}.` : "Not signed off."}</span></td>
                <td><span className="flex flex-wrap justify-end gap-1"><Button small kind="quiet" onClick={() => setOpen({ rule: r, mode: "history" })}>Versions</Button>{admin && <><Button small onClick={() => setOpen({ rule: r, mode: "edit" })}>Update</Button>{!r.signed_off_by && <Button small kind="quiet" onClick={async () => { await api(`/rules/${r.id}/sign-off`, { method: "POST" }); reload(); }}>Sign off</Button>}</>}</span></td></tr>))}</tbody></table>) : <Empty title="No rule in force for this selection" />; }}</Ready>
        </Panel>
        {admin && coverage.data && <LocalRates total={coverage.data.local_rates} files={coverage.data.rate_files} onDone={reload} />}
      </div>
      {open?.mode === "edit" && <RuleForm rule={open.rule} onDone={() => { setOpen(null); reload(); }} />}
      {open?.mode === "history" && <HistoryDialog rule={open.rule} onClose={() => setOpen(null)} />}
    </Page>
  );
}
export default function RulesPage() { return <Suspense><Rules /></Suspense>; }
