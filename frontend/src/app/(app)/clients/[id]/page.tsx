"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useCanEdit } from "@/components/shell";
import { Status, ThresholdBar, shortStatus } from "@/components/status";
import { TileMap } from "@/components/tile-map";
import { Empty, LinkButton, Notice, Page, Panel, Ready, cx } from "@/components/ui";
import { useApi } from "@/lib/api";
import { day, money, period, today } from "@/lib/format";
import type { Analysis, StateResult } from "@/lib/types";

const FILTERS: Record<string, [string, (s: StateResult) => boolean]> = {
  all: ["All states", () => true],
  nexus: ["Nexus states", (s) => s.economic.outcome === "MET" || s.physical.outcome === "ESTABLISHED"],
  register: ["Registration required", (s) => s.registration_required === "YES" && !s.registered],
  registered: ["Registration completed", (s) => s.registered],
  collection: ["Collection required", (s) => s.collection === "COLLECT" || s.collection === "REGISTER_FIRST"],
  returns: ["Returns due", (s) => s.returns_status === "Due" || s.returns_status === "Overdue"],
  payments: ["Payments due", (s) => (s.amount_due ?? 0) > 0],
  approaching: ["Approaching nexus", (s) => s.approaching],
  review: ["Professional review", (s) => s.badges.includes("PROFESSIONAL REVIEW REQUIRED")],
  none: ["No nexus", (s) => s.status === "NO NEXUS IDENTIFIED"],
  economic: ["Economic nexus", (s) => s.economic.outcome === "MET"],
  physical: ["Physical nexus", (s) => s.physical.outcome === "ESTABLISHED"],
  filing: ["Return filing required", (s) => s.filing_required === "YES" || s.filing_required === "AFTER_REGISTRATION"],
};
const MENU = ["all", "nexus", "register", "registered", "collection", "returns", "payments", "approaching", "review", "none"];

const REG_LABEL: Record<string, [string, string]> = { YES: ["YES", "Required"], REVIEW: ["REVIEW", "Review"], NO: ["NO", "Not required"] };
const COLLECT: Record<StateResult["collection"], string> = { COLLECT: "Collect", REGISTER_FIRST: "Once registered", WAIT_FOR_PERMIT: "Waiting for permit", REVIEW: "Under review", NO: "No" };
const FILING: Record<StateResult["filing_required"], string> = { YES: "Required", AFTER_REGISTRATION: "Once registered", REVIEW: "Under review", NO: "No" };

export default function Dashboard() {
  const { id } = useParams<{ id: string }>();
  const [filter, setFilter] = useState("all");
  const [asOf, setAsOf] = useState("");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<"state" | "sales" | "percent">("sales");
  const data = useApi<Analysis>(`/companies/${id}/analysis${asOf ? `?as_of=${asOf}` : ""}`);
  const edit = useCanEdit();
  const base = `/clients/${id}`;
  const [label, test] = FILTERS[filter];

  return (
    <Page title={data.data?.company.legal_name ?? "Dashboard"} lead={data.data && `Position as of ${day(data.data.as_of)}`}
      actions={<><label className="flex items-center gap-2 text-sm"><span className="text-soft">View as of</span><input type="date" className="field w-auto" max={today()} min="2018-07-01" value={asOf} onChange={(e) => setAsOf(e.target.value)} /></label>
        <LinkButton href={`${base}/reports`}>Reports</LinkButton>{edit && <LinkButton href={`${base}/sales`} kind="primary">Add sales data</LinkButton>}</>}>
      <Ready of={data}>{(a) => {
        const m = a.summary;
        const tiles: [string, number | string, string, string?][] = [
          ["Economic nexus", m.economic, "economic"], ["Physical nexus", m.physical, "physical"], ["To register", m.registration_required, "register", m.registration_required ? "text-bad-ink" : ""],
          ["Collection required", m.collection, "collection"], ["Return filing required", m.filing, "filing"], ["Payments due", m.payments_due, "payments", m.payments_due ? "text-bad-ink" : ""],
          ["Approaching nexus", m.approaching, "approaching"], ["Professional review", m.review, "review"],
        ];
        const rows = a.states.filter(test).filter((s) => `${s.name} ${s.state}`.toLowerCase().includes(q.toLowerCase()))
          .sort((x, y) => (sort === "state" ? 0 : sort === "sales" ? y.totals.gross - x.totals.gross : y.economic.percent - x.economic.percent) || x.name.localeCompare(y.name));
        const head = (key: typeof sort, text: string, num?: boolean) => <th className={num ? "num" : ""} aria-sort={sort === key ? (key === "state" ? "ascending" : "descending") : undefined}><button type="button" className={cx("font-semibold hover:text-ink", sort === key && "text-ink underline underline-offset-4")} onClick={() => setSort(key)}>{text}</button></th>;
        return (
          <div className="space-y-5">
            {a.warnings.length > 0 && <Notice tone="warn"><ul className="space-y-0.5">{a.warnings.map((w) => <li key={w}>{w}</li>)}</ul></Notice>}
            <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_400px]">
              <Panel title={`${m.analyzed} jurisdictions analysed`} note="50 states and the District of Columbia. Select one for its full report."><TileMap states={a.states} base={base} dim={(s) => !test(s)} /></Panel>
              <div className="flex min-w-0 flex-col gap-5">
                <Panel title="At a glance">
                  <dl className="grid grid-cols-2 gap-x-5">
                    {tiles.map(([name, n, key, tone]) => (
                      <div key={key} className="border-b border-line">
                        <button type="button" aria-pressed={filter === key} onClick={() => setFilter(filter === key ? "all" : key)} className={cx("flex w-full items-baseline justify-between gap-2 py-2 text-left hover:text-brand", filter === key && "font-semibold text-brand")}>
                          <dt className="text-sm">{name}</dt><dd className={cx("text-xl font-bold tabular-nums", tone)}>{n}</dd>
                        </button>
                      </div>))}
                  </dl>
                  <p className="mt-3 text-sm text-soft">{money(m.total_sales)} in sales over 12 months. {m.amount_due > 0 && `${money(m.amount_due, true)} calculated as unpaid. `}{m.exposure > 0 && `${m.exposure} ${m.exposure === 1 ? "state has" : "states have"} possible past liability.`}</p>
                </Panel>
                <Panel title="Next deadlines" actions={<LinkButton small kind="quiet" href={`${base}/returns`}>Full calendar</LinkButton>}>
                  {m.next_deadlines.length ? <ul className="divide-y divide-line">{m.next_deadlines.map((d) => (
                    <li key={d.state + d.period_end} className="flex items-center justify-between gap-3 py-2"><span><b className="font-semibold">{d.name}</b> <span className="text-soft">{period(d.period_start, d.period_end)}</span></span><span className="flex items-center gap-2 text-sm whitespace-nowrap">{d.status === "Overdue" && <Status value="Overdue" />}{day(d.due)}</span></li>))}</ul>
                    : <p className="py-2 text-soft">Record a registration with its filing frequency to see due dates here.</p>}
                </Panel>
              </div>
            </div>
            <Panel flush title={label} note={`${rows.length} of ${a.states.length}`} actions={
              <><input type="search" aria-label="Search states" placeholder="Search states" className="field w-40" value={q} onChange={(e) => setQ(e.target.value)} />
                <select aria-label="Filter states" className="field w-auto" value={filter} onChange={(e) => setFilter(e.target.value)}>{[...MENU, ...(MENU.includes(filter) ? [] : [filter])].map((k) => <option key={k} value={k}>{FILTERS[k][0]}</option>)}</select></>}>
              {!rows.length ? <Empty title="No state fits this filter" /> : (
                <table className="grid-table mt-2">
                  <thead><tr>{head("state", "State")}{head("sales", "Sales, 12 months", true)}{head("percent", "Against threshold")}<th>Nexus</th><th>Registration</th><th>Collection</th><th>Return filing</th><th>Payment</th><th>Status</th></tr></thead>
                  <tbody>{rows.map((s) => (
                    <tr key={s.state} className="hover:bg-sunken/60">
                      <td><Link className="link font-semibold" href={`${base}/states/${s.state}`}>{s.name}</Link></td>
                      <td className="num">{money(s.totals.gross)}</td>
                      <td>{s.economic.applicable ? <ThresholdBar percent={s.economic.percent} outcome={s.economic.outcome} /> : <span className="text-soft">No sales tax</span>}</td>
                      <td>{[s.economic.outcome === "MET" && "Economic", s.physical.outcome === "ESTABLISHED" && "physical"].filter(Boolean).join(", ").replace(/^p/, "P") || (s.economic.outcome === "UNCERTAIN" || s.physical.outcome === "REVIEW" ? "To confirm" : <span className="text-soft">None</span>)}</td>
                      <td>{s.registered ? <Status value={s.registration_status} /> : ["Application In Progress", "Submitted", "Rejected"].includes(s.registration_status) ? <Status value={s.registration_status} /> : <Status value={REG_LABEL[s.registration_required][0]} label={REG_LABEL[s.registration_required][1]} />}</td>
                      <td className={cx(s.collection === "NO" && "text-soft")}>{COLLECT[s.collection]}</td>
                      <td className={cx(s.filing_required === "NO" && "text-soft")}>{s.returns_status ? <Status value={s.returns_status} /> : FILING[s.filing_required]}</td>
                      <td>{s.payment_status ? <><Status value={s.payment_status} label={{ "Payment Overdue": "Overdue", "Payment Required": "Due", "No Payment Due": "None due" }[s.payment_status]} />{(s.amount_due ?? 0) > 0 && <span className="block text-soft">{money(s.amount_due, true)}</span>}</> : <span className="text-soft">None</span>}</td>
                      <td><Status value={s.status} label={shortStatus(s.status)} /></td>
                    </tr>))}
                  </tbody>
                </table>)}
            </Panel>
            <p className="max-w-[80ch] text-sm text-soft">{a.disclaimer}</p>
          </div>);
      }}</Ready>
    </Page>
  );
}
