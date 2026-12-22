"use client";
import { useParams, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { day, money, pct, period, today } from "@/lib/format";
import type { Calendar, Period } from "@/lib/types";
import { useCanEdit } from "./shell";
import { Status } from "./status";
import { Button, Dialog, Empty, Field, LinkButton, Notice, Official, Page, Panel, Ready, SourceLine, Tabs, formValues, useSubmit } from "./ui";

/** Short tags keep the payments table inside a laptop screen. */
const PAY_LABEL: Record<string, string> = { "Payment Overdue": "Overdue", "Payment Required": "Due", "No Payment Due": "None due" };
const NUM = ["liability_override", "tax_collected", "credits", "paid"];

function PeriodDialog({ companyId, row, onDone }: { companyId: string; row: Period; onDone: () => void }) {
  const edit = useCanEdit();
  const { busy, error, onSubmit } = useSubmit(async (form) => {
    const v = formValues(form, NUM);
    await api(`/companies/${companyId}/returns`, { method: "PUT", body: { ...v, credits: v.credits ?? 0, paid: v.paid ?? 0, state: row.state, period_start: row.period_start, period_end: row.period_end } });
    onDone();
  });
  const f = row.figures;
  const lines: [string, string][] = [
    ["Gross sales", money(f.gross, true)], ["Exempt, resale and other", money(f.exempt, true)], ["Marketplace sales", money(f.marketplace, true)], ["Returns and refunds", money(f.returns, true)], ["Direct taxable sales", money(f.direct_taxable, true)],
    ["Rate used", pct(row.rate_used)], ["Tax liability", money(row.liability, true) || "Not calculated"], ["Tax collected", money(row.tax_collected, true) || "Not given"], ["Collected less liability", money(row.difference, true) || "Not known"], ["Marketplace tax remitted by others", money(f.marketplace_tax, true)], ["Credits", money(row.credits, true)], ["Already paid", money(row.paid, true)], ["Net payable", money(row.net_due, true) || "Not calculated"],
  ];
  const own = row.liability_basis === "Entered from the return" ? row.liability : null;
  return (
    <Dialog wide title={`${row.name}, ${period(row.period_start, row.period_end)}`} onClose={onDone}>
      <div className="grid gap-6 md:grid-cols-2">
        <div>
          <h3 className="mb-1 font-semibold">Working</h3>
          <dl>{lines.map(([k, v], i) => <div key={k} className={`flex justify-between gap-3 border-b border-line py-1.5 ${i === lines.length - 1 ? "font-bold" : ""}`}><dt className="text-sm">{k}</dt><dd className="tabular-nums">{v}</dd></div>)}</dl>
          <p className="mt-2 text-sm text-soft">Liability basis: {row.liability_basis.toLowerCase()}. The amount due starts from the larger of liability and tax collected, because tax collected from customers belongs to the state.</p>
          {f.notes.map((n) => <Notice key={n} tone="warn" className="mt-2">{n}</Notice>)}
        </div>
        <form onSubmit={onSubmit}><fieldset disabled={!edit} className="grid gap-4 sm:grid-cols-2">
          <Field label="Filed on"><input name="filed_on" type="date" max={today()} defaultValue={row.filed_on ?? ""} /></Field>
          <Field label="Confirmation number"><input name="confirmation" maxLength={120} defaultValue={row.confirmation ?? ""} /></Field>
          <Field label="Liability on the return" hint="Replaces the calculated figure."><input name="liability_override" type="number" step="0.01" min={0} defaultValue={own ?? ""} /></Field>
          <Field label="Tax collected" hint="Leave empty to use the sales data."><input name="tax_collected" type="number" step="0.01" min={0} defaultValue={row.entered_collected ?? ""} /></Field>
          <Field label="Credits and prepayments"><input name="credits" type="number" step="0.01" min={0} defaultValue={row.credits || ""} /></Field>
          <Field label="Amount paid"><input name="paid" type="number" step="0.01" min={0} defaultValue={row.paid || ""} /></Field>
          <Field label="Paid on"><input name="paid_on" type="date" max={today()} defaultValue={row.paid_on ?? ""} /></Field>
          <Field label="Notes" className="sm:col-span-2"><textarea name="notes" rows={2} maxLength={5000} defaultValue={row.notes ?? ""} /></Field>
          {error && <Notice tone="bad" className="sm:col-span-2">{error}</Notice>}
          {edit && <div className="sm:col-span-2"><Button type="submit" kind="primary" busy={busy}>Save</Button></div>}
        </fieldset></form>
      </div>
      <div className="mt-5 border-t border-line pt-3"><SourceLine rule={row.rule} /></div>
    </Dialog>
  );
}

/** Returns and payments are two views of the same filing periods. */
export function Periods({ mode }: { mode: "returns" | "payments" }) {
  const { id } = useParams<{ id: string }>();
  const [view, setView] = useState<"open" | "all">("open");
  const [state, setState] = useState(useSearchParams().get("state") ?? "");
  const [open, setOpen] = useState<Period | null>(null);
  const cal = useApi<Calendar>(`/companies/${id}/calendar`);
  const links = useApi<{ state: string; value: Record<string, string | null> }[]>("/rules?category=AUTHORITY");
  const pay = mode === "payments";
  const portal = (st: string) => links.data?.find((r) => r.state === st)?.value[pay ? "pay_url" : "file_url"];
  const isOpen = (r: Period) => (pay ? r.payment_status !== "No Payment Due" && !(r.payment_status === "Not calculated" && r.filed_on) : !r.filed_on);
  return (
    <Page title={pay ? "Payments" : "Returns"} lead={pay ? "Tax worked out for each filing period, set against what was collected and paid." : "Due dates move past weekends and federal holidays. The state's own rule is linked on each row."} actions={<LinkButton href={`/api/companies/${id}/reports/${pay ? "liability" : "calendar"}?format=xlsx`}>Download Excel</LinkButton>}>
      <Ready of={cal}>{(c) => {
        const states = [...new Map(c.rows.map((r) => [r.state, r.name]))];
        const rows = c.rows.filter((r) => (view === "all" || isOpen(r)) && (!state || r.state === state));
        const owed = rows.filter((r) => ["Payment Required", "Payment Overdue"].includes(r.payment_status));
        return (
          <div className="space-y-4">
            {c.missing.length > 0 && <Notice tone="warn"><p className="font-semibold">Some registrations are missing details</p><ul>{c.missing.map((m) => <li key={m.state}>{m.name}: {m.reason}</li>)}</ul></Notice>}
            <div className="flex flex-wrap items-center gap-3"><Tabs label="Show" value={view} onChange={setView} items={{ open: pay ? "Open" : "Not filed", all: "All periods" }} />
              {states.length > 1 && <select aria-label="State" className="field w-auto" value={state} onChange={(e) => setState(e.target.value)}><option value="">All states</option>{states.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>}
              {pay && owed.length > 0 && <p>Outstanding: <b>{money(owed.reduce((t, r) => t + (r.net_due ?? 0), 0), true)}</b> over {owed.length} {owed.length === 1 ? "period" : "periods"}</p>}</div>
            <Panel flush>
              {!rows.length ? <Empty title={c.rows.length ? "Nothing open" : "No filing periods yet"}>{!c.rows.length && "Periods appear once a registration has a status of Approved or Active, an effective date and a filing frequency."}</Empty> : pay ? (
                <table className="grid-table"><thead><tr><th>State</th><th>Period</th><th className="num">Direct taxable</th><th className="num">Liability</th><th className="num">Collected</th><th className="num">Difference</th><th className="num">Paid and credits</th><th className="num">Net payable</th><th>Due</th><th>Status</th><th>Portal</th><th /></tr></thead>
                  <tbody>{rows.map((r) => <tr key={r.state + r.period_end}><td className="font-semibold">{r.name}</td><td className="whitespace-nowrap">{period(r.period_start, r.period_end)}</td><td className="num">{money(r.figures.direct_taxable)}</td><td className="num">{money(r.liability, true) || "No sales"}</td><td className="num">{money(r.tax_collected, true) || "Not given"}</td>
                    <td className="num">{r.difference && Math.abs(r.difference) >= 1 ? <Status value="Payment Required" label={money(r.difference, true)} /> : r.difference != null ? "Matches" : ""}</td><td className="num">{money(r.paid + r.credits, true)}</td><td className="num font-bold">{money(r.net_due, true)}</td><td className="whitespace-nowrap">{day(r.payment_due) || "To confirm"}</td><td><Status value={r.payment_status} label={PAY_LABEL[r.payment_status]} /></td><td><Official href={portal(r.state)}>Pay</Official></td><td><Button small onClick={() => setOpen(r)}>Open</Button></td></tr>)}</tbody></table>
              ) : (
                <table className="grid-table"><thead><tr><th>Due</th><th>State</th><th>Period</th><th>Frequency</th><th>Status</th><th>Zero return</th><th>Filed on</th><th>Confirmation</th><th>Portal</th><th /></tr></thead>
                  <tbody>{rows.map((r) => <tr key={r.state + r.period_end}><td className="font-semibold whitespace-nowrap">{day(r.due) || "To confirm"}{r.due && r.due !== r.statutory_due && <span className="block text-sm font-normal text-soft">Moved from {day(r.statutory_due)}</span>}</td><td className="font-semibold">{r.name}</td><td className="whitespace-nowrap">{period(r.period_start, r.period_end)}</td><td>{r.frequency}</td><td><Status value={r.status} /></td><td>{r.zero_return === "YES" ? "Required" : r.zero_return === "NO" ? "Not required" : "Check with state"}</td><td className="whitespace-nowrap">{day(r.filed_on)}</td><td>{r.confirmation}</td><td><Official href={portal(r.state)}>File</Official></td><td><Button small onClick={() => setOpen(r)}>Open</Button></td></tr>)}</tbody></table>)}
            </Panel>
          </div>);
      }}</Ready>
      {open && <PeriodDialog companyId={id} row={open} onDone={() => { setOpen(null); void cal.reload(); }} />}
    </Page>
  );
}
