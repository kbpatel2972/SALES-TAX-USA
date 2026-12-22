"use client";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import type { ReactNode } from "react";
import { SalesChart } from "@/components/sales-chart";
import { Status, ThresholdBar } from "@/components/status";
import { LinkButton, Notice, Official, Page, Panel, Ready, SourceLine } from "@/components/ui";
import { useApi, useReference } from "@/lib/api";
import { count, day, money, pct, period, threshold } from "@/lib/format";
import type { Period, RuleRef, Sales, StateResult } from "@/lib/types";

interface Detail { as_of: string; state: StateResult; returns: Period[]; missing: string[]; sales: Sales[]; rules: Record<string, (RuleRef & { value: Record<string, unknown> }) | null>; disclaimer: string }

const Facts = ({ rows }: { rows: [string, ReactNode][] }) => (
  <dl className="grid grid-cols-1 gap-x-8 sm:grid-cols-2">{rows.map(([k, v]) => <div key={k} className="flex items-baseline justify-between gap-4 border-b border-line py-2"><dt className="text-sm text-soft">{k}</dt><dd className="text-right font-semibold">{v || "None"}</dd></div>)}</dl>
);

export default function StateDetail() {
  const { id, state } = useParams<{ id: string; state: string }>();
  const data = useApi<Detail>(`/companies/${id}/analysis/${state}`);
  const ref = useReference();
  const base = `/clients/${id}`;
  return (
    <Page title={data.data?.state.name ?? state} lead={data.data && <span className="flex flex-wrap gap-1.5">{data.data.state.badges.map((b) => <Status key={b} value={b} />)}</span>}
      actions={<><LinkButton href={base}><ArrowLeft className="size-4" aria-hidden />Dashboard</LinkButton><LinkButton href={`${base}/registrations?state=${state}`} kind="primary">Registration record</LinkButton></>}>
      <Ready of={data}>{({ state: s, returns, missing, sales, rules, disclaimer }) => {
        const e = s.economic;
        const filing = rules.FILING?.value as { zero_return?: string; frequency_note?: string } | undefined;
        const penalty = rules.PENALTY?.value as { late_filing: string; late_payment: string; interest: string } | undefined;
        const rate = rules.STATE_RATE?.value as { rate: string; uniform: boolean } | undefined;
        const sourcing = rules.SOURCING?.value as { intrastate: string; interstate: string } | undefined;
        return (
          <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
            <div className="min-w-0 space-y-5">
              <Panel title="Conclusion" note={s.certainty}>
                <Facts rows={[["Registration required", s.registration_required === "YES" ? "Yes" : s.registration_required === "NO" ? "No" : "Needs review"], ["Stage", s.stage], ["Register by", day(s.register_by)], ["Collection start under the rule", day(s.collect_from)]]} />
                {s.registration_reasons.map((r) => <p key={r} className="mt-3">{r}</p>)}
                <p className="mt-3">{s.collection_text}</p>
                {s.actions.length > 0 && <><h3 className="mt-4 font-semibold">What to do</h3><ol className="mt-1 list-decimal space-y-1 pl-5">{s.actions.map((x) => <li key={x}>{x}</li>)}</ol></>}
                {s.review_points.length > 0 && <Notice tone="warn" className="mt-4"><p className="font-semibold">For professional review</p><ul className="mt-1 list-disc space-y-1 pl-4">{s.review_points.map((x) => <li key={x}>{x}</li>)}</ul></Notice>}
              </Panel>

              <Panel title="Economic nexus">
                {e.applicable ? <>
                  <div className="mb-2 flex flex-wrap items-center gap-3"><ThresholdBar percent={e.percent} outcome={e.outcome} /><span className="text-soft">of the threshold, {e.window}</span></div>
                  <Facts rows={[["Relevant sales", money(e.relevant_sales)], ["Threshold", threshold(e)], ["Transactions", count(e.transactions) || "0"], ["Above the limit by", money(e.excess)], ["Measurement period", e.period], ["Marketplace sales", e.marketplace === "INCLUDE" ? "Counted" : "Left out"], ["First met in the data", day(e.established_on) || "Not met"], ["Collection start", day(e.collection_start) || "Not triggered"]]} />
                  <h3 className="mt-4 font-semibold">How this was worked out</h3>
                  <ol className="mt-1 list-decimal space-y-1 pl-5">{e.steps.map((x) => <li key={x}>{x}</li>)}</ol>
                  {!!e.exclusions?.length && <p className="mt-3 text-sm">Exclusions to check: {e.exclusions.join("; ")}.</p>}
                  <div className="mt-4 border-t border-line pt-3"><SourceLine rule={e.rule} /></div>
                </> : <p>{e.steps[0]}</p>}
              </Panel>

              <Panel title="Physical nexus" actions={<LinkButton small kind="quiet" href={`${base}/profile`}>Edit presence</LinkButton>}>
                {!s.physical.items.length ? <p className="text-soft">No physical presence is recorded in {s.name}.</p> : s.physical.items.map((i, n) => (
                  <div key={n} className="border-b border-line py-3 first:pt-0 last:border-0 last:pb-0">
                    <p className="flex flex-wrap items-center gap-2 font-semibold">{i.label}<Status value={i.result === "ESTABLISHED" ? "PHYSICAL NEXUS IDENTIFIED" : i.result === "REVIEW" ? "REVIEW" : "NO"} label={i.result === "ESTABLISHED" ? "Nexus identified" : i.result === "REVIEW" ? "Review" : "No effect"} />
                      <span className="text-sm font-normal text-soft">{i.start_date ? `From ${day(i.start_date)}` : "No start date"}{i.end_date && ` to ${day(i.end_date)}`}{i.days_per_year != null && `, ${i.days_per_year} days a year`}</span></p>
                    {i.details && <p className="text-sm">{i.details}</p>}
                    <p className="mt-1">{i.implication}</p>
                    {i.info_needed.length > 0 && <p className="mt-1 text-sm">Still needed: {i.info_needed.join("; ")}.</p>}
                    {s.has_tax && <div className="mt-2"><SourceLine rule={i.rule} /></div>}
                  </div>))}
              </Panel>

              <Panel title="Sales by period" actions={<LinkButton small kind="quiet" href={`${base}/sales?state=${state}`}>Edit sales</LinkButton>}>
                {sales.length ? <SalesChart sales={sales} /> : <p className="text-soft">No sales into {s.name} have been entered.</p>}
              </Panel>

              {(returns.length > 0 || missing.length > 0) && <Panel flush title="Returns and payments" actions={<LinkButton small kind="quiet" href={`${base}/payments?state=${state}`}>Open payments</LinkButton>}>
                {missing.map((m) => <p key={m} className="px-4 pb-3">{m}</p>)}
                {returns.length > 0 && <table className="grid-table"><thead><tr><th>Period</th><th>Due</th><th>Return</th><th className="num">Liability</th><th className="num">Net due</th><th>Payment</th></tr></thead>
                  <tbody>{returns.slice(-12).reverse().map((r) => <tr key={r.period_end}><td>{period(r.period_start, r.period_end)}</td><td>{day(r.due) || "To confirm"}</td><td><Status value={r.status} /></td><td className="num">{money(r.liability, true) || "No sales"}</td><td className="num">{money(r.net_due, true)}</td><td><Status value={r.payment_status} /></td></tr>)}</tbody></table>}
              </Panel>}
            </div>

            <div className="min-w-0 space-y-5">
              {s.has_tax && <Panel title="State tax authority">
                <p className="font-semibold">{s.authority ?? "Not verified yet"}</p>
                <ul className="mt-2 space-y-1.5"><li><Official href={s.authority_links.register_url}>Register</Official></li><li><Official href={s.authority_links.file_url}>File returns</Official></li><li><Official href={s.authority_links.pay_url}>Make a payment</Official></li><li><Official href={s.authority_links.website}>Website</Official></li></ul>
                <div className="mt-3 border-t border-line pt-3"><SourceLine rule={rules.AUTHORITY} /></div>
              </Panel>}
              {s.has_tax && <>
                <Panel title="Rate and sourcing">
                  <p><b>{pct(rate?.rate)}</b> statewide{rate?.uniform ? ". No general local tax." : ", plus any local tax."}</p>
                  {sourcing && <p className="mt-1">In-state sales: {sourcing.intrastate.toLowerCase()}. Sales from outside the state: {sourcing.interstate.toLowerCase()}.</p>}
                  <div className="mt-3 border-t border-line pt-3"><SourceLine rule={rules.STATE_RATE} /></div>
                </Panel>
                <Panel title="Filing and penalties">
                  <p>Frequency on record: <b>{s.filing_frequency ?? "none"}</b>. {filing?.frequency_note}</p>
                  <p className="mt-2">Zero returns: {filing?.zero_return === "YES" ? "required while registered." : filing?.zero_return === "NO" ? "not required." : "not confirmed, so check with the state."}</p>
                  {penalty && <dl className="mt-3 space-y-2 text-sm">{([["Late filing", penalty.late_filing], ["Late payment", penalty.late_payment], ["Interest", penalty.interest]] as const).map(([k, v]) => <div key={k}><dt className="text-soft">{k}</dt><dd>{v}</dd></div>)}</dl>}
                  <div className="mt-3 space-y-3 border-t border-line pt-3"><SourceLine rule={rules.FILING} /><SourceLine rule={rules.PENALTY} /></div>
                </Panel>
              </>}
              <Panel title="Look up"><ul className="space-y-1.5"><li><Link className="link" href={`/taxability?state=${state}`}>What is taxable in {s.name}</Link></li>{ref && s.has_tax && <li><Link className="link" href={`${base}/rates`}>Calculate a rate for an address</Link></li>}<li><Link className="link" href={`/rules?category=ECONOMIC_NEXUS&state=${state}`}>Past versions of this rule</Link></li></ul></Panel>
              <p className="text-sm text-soft">{disclaimer}</p>
            </div>
          </div>);
      }}</Ready>
    </Page>
  );
}
