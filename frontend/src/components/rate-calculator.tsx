"use client";
import { useState } from "react";
import { api, useReference } from "@/lib/api";
import { day, money, pct, today } from "@/lib/format";
import type { Confidence, Location, RuleRef } from "@/lib/types";
import { Button, ConfidenceTag, Field, Loading, Notice, Official, Options, Page, Panel, SourceLine, formValues, useSubmit } from "./ui";

interface Result {
  error?: string; state: string; sourcing: string | null; combined_rate: number; tax: number; local_status: string; range: [number, number] | null; steps: string[]; warnings: string[]; rate_rule: RuleRef | null; sourcing_rule: RuleRef | null;
  components: { kind: string; name: string; rate: number; effective_from: string; source_url: string | null; confidence: Confidence }[]; taxability: { treatment: string; notes: string | null; rule: RuleRef | null };
}
const LEVELS = ["state", "county", "city", "district", "other"];

export function RateCalculator({ locations }: { locations?: Location[] }) {
  const ref = useReference();
  const [from, setFrom] = useState(locations?.length ? String(locations[0].id) : "other");
  const [result, setResult] = useState<Result | null>(null);
  const { busy, error, onSubmit } = useSubmit(async (form) => {
    setResult(null);
    const v = formValues(form, ["amount"]);
    const loc = locations?.find((l) => String(l.id) === from);
    const ship_from = loc ? { state: loc.state, zip: loc.zip, city: loc.city } : { state: v.from_state, zip: v.from_zip, city: v.from_city, county: v.from_county };
    const r = await api<Result>("/rates/calculate", { body: { ship_from, ship_to: { state: v.state, zip: v.zip, city: v.city, county: v.county }, category: v.category, amount: v.amount, date: v.date } });
    if (r.error) throw new Error(r.error);
    setResult(r);
  });
  if (!ref) return <Loading />;
  return (
    <Page title="Rate calculator" lead="The rate follows the ship-from and ship-to addresses the state's sourcing rule points to. A head office or billing address does not decide it.">
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Panel title="The sale">
          <form onSubmit={onSubmit} className="space-y-5">
            <fieldset className="grid gap-4 sm:grid-cols-3"><legend className="mb-2 font-semibold">Ships from</legend>
              {!!locations?.length && <Field label="Location" required className="sm:col-span-3"><select value={from} onChange={(e) => setFrom(e.target.value)}>{locations.map((l) => <option key={l.id} value={l.id}>{l.label}, {[l.city, l.state].filter(Boolean).join(", ")}</option>)}<option value="other">Another address</option></select></Field>}
              {from === "other" && <><Field label="State" required><select name="from_state" defaultValue=""><Options from={ref.states} blank="Choose" /></select></Field><Field label="City"><input name="from_city" maxLength={120} /></Field><Field label="County"><input name="from_county" maxLength={120} /></Field><Field label="ZIP or ZIP+4"><input name="from_zip" pattern="\d{5}(-\d{4})?" /></Field></>}
            </fieldset>
            <fieldset className="grid gap-4 sm:grid-cols-3"><legend className="mb-2 font-semibold">Ships to</legend>
              <Field label="State" required><select name="state" defaultValue=""><Options from={ref.states} blank="Choose" /></select></Field><Field label="City"><input name="city" maxLength={120} /></Field><Field label="County"><input name="county" maxLength={120} /></Field><Field label="ZIP or ZIP+4"><input name="zip" pattern="\d{5}(-\d{4})?" /></Field>
              <p className="text-sm text-soft sm:col-span-3">In 19 states the ZIP+4 gives the exact rate. Texas, California and Illinois list rates by city, and Florida and New York by county.</p>
            </fieldset>
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Category" required><select name="category"><Options from={ref.categories} /></select></Field><Field label="Amount before tax" required><input name="amount" type="number" min={0} step="0.01" defaultValue="100" /></Field><Field label="Date of sale" required hint="Past dates use the rate then in force."><input name="date" type="date" defaultValue={today()} min="2023-01-01" /></Field>
            </div>
            {error && <Notice tone="bad">{error}</Notice>}
            <Button type="submit" kind="primary" busy={busy}>Calculate</Button>
          </form>
        </Panel>
        {result ? <Panel title="Result">
          {result.local_status === "MISSING" && <Notice tone="bad" className="mb-3"><b>State rate only.</b> Local rates for this address are not loaded. Do not invoice from this figure.</Notice>}
          {result.range && <Notice tone="warn" className="mb-3"><b>More than one rate is possible here.</b> The parts below show {pct(result.combined_rate)}, one of the possible rates. Do not invoice until the address is narrowed.</Notice>}
          <div className="flex flex-wrap items-baseline gap-x-6"><p className="text-4xl font-bold tracking-tight tabular-nums">{result.range ? `${pct(result.range[0])} to ${pct(result.range[1])}` : pct(result.combined_rate)}</p><p>{result.taxability.treatment === "NO" ? "Not taxable, so no tax is charged." : result.range ? "" : `${money(result.tax, true)} tax${result.taxability.treatment === "CONDITIONAL" ? " if the sale is taxable" : ""}`}</p></div>
          <table className="grid-table my-4"><tbody>{LEVELS.map((k) => {
            const parts = result.components.filter((c) => c.kind === k);
            return parts.length ? parts.map((c) => <tr key={k + c.name}><td className="capitalize">{k}</td><td>{c.name}<span className="block text-soft">From {day(c.effective_from)}. <Official href={c.source_url}>Source</Official> <ConfidenceTag level={c.confidence} /></span></td><td className="num font-semibold">{pct(c.rate)}</td></tr>)
              : <tr key={k} className="text-soft"><td className="capitalize">{k}</td><td>{result.local_status === "MISSING" ? "Not loaded" : "None on file"}</td><td className="num" /></tr>;
          })}</tbody></table>
          <h3 className="font-semibold">How this was worked out</h3><ol className="mt-1 list-decimal space-y-1 pl-5">{result.steps.map((s) => <li key={s}>{s}</li>)}</ol>
          {result.warnings.length > 0 && <Notice tone="warn" className="mt-4"><ul className="space-y-1">{result.warnings.map((w) => <li key={w}>{w}</li>)}</ul></Notice>}
          <div className="mt-4 space-y-3 border-t border-line pt-3">{result.taxability.rule && <div><p className="text-sm font-semibold">Taxability</p><SourceLine rule={result.taxability.rule} /></div>}{result.sourcing_rule && <div><p className="text-sm font-semibold">Sourcing</p><SourceLine rule={result.sourcing_rule} /></div>}</div>
        </Panel> : <Panel title="Result"><p className="text-soft">Enter the sale to see each part of the rate, the sourcing rule applied and what still needs checking.</p></Panel>}
      </div>
    </Page>
  );
}
