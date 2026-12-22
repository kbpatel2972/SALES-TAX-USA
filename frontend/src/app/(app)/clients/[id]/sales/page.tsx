"use client";
import { Download, Upload } from "lucide-react";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useCanEdit } from "@/components/shell";
import { Button, ConfirmButton, Dialog, Empty, Field, LinkButton, Notice, Options, Page, Panel, Ready, formValues, useSubmit } from "@/components/ui";
import { api, useApi, useReference } from "@/lib/api";
import { count, money, period, stamp } from "@/lib/format";
import type { Batch, Sales } from "@/lib/types";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const MAIN: [keyof Sales, string, string?][] = [
  ["gross_sales", "Gross sales", "Everything sold into the state, marketplace sales included, before returns."], ["transactions", "Number of transactions"], ["taxable_sales", "Taxable sales"], ["exempt_sales", "Exempt sales"],
  ["wholesale_sales", "Wholesale sales"], ["resale_sales", "Resale sales"], ["nontaxable_sales", "Non-taxable sales"], ["returns", "Returns and refunds"],
];
const CHANNEL: [keyof Sales, string][] = [["marketplace_sales", "Marketplace sales"], ["direct_sales", "Direct website sales"], ["other_sales", "Other sales"]];
const SPLIT: [keyof Sales, string, string?][] = [
  ["marketplace_taxable", "Marketplace taxable sales"], ["marketplace_transactions", "Marketplace transactions"], ["service_digital_sales", "Services and digital sales", "The part of gross sales that is not physical goods."],
  ["tax_collected", "Sales tax collected"], ["marketplace_tax_collected", "Tax collected by marketplaces"], ["tax_liability", "Sales tax liability", "From the client's own tax engine, if there is one."],
];
const NUMBERS = [...MAIN, ...CHANNEL, ...SPLIT].map(([k]) => k as string);
const UNKNOWN_OK = new Set(SPLIT.map(([k]) => k as string));

function SalesDialog({ companyId, value, state, onDone }: { companyId: string; value?: Sales; state?: string; onDone: () => void }) {
  const ref = useReference();
  const now = new Date();
  const [type, setType] = useState(value?.period_type ?? "month");
  const [y0, m0] = value ? value.period_start.split("-").map(Number) : [now.getFullYear(), now.getMonth() || 1];
  const { busy, error, onSubmit } = useSubmit(async (form) => {
    const { year, part, ...rest } = formValues(form, [...NUMBERS, "year", "part"]);
    for (const k of NUMBERS) if (rest[k] == null && !UNKNOWN_OK.has(k)) rest[k] = 0;
    if (Object.values(rest).some((v) => typeof v === "number" && Number.isNaN(v))) throw new Error("Amounts must be numbers.");
    const month = type === "year" ? 1 : Number(part);
    await api(`/companies/${companyId}/sales${value ? `/${value.id}` : ""}`, { method: value ? "PUT" : "POST", body: { ...rest, period_type: type, period_start: `${year}-${String(month).padStart(2, "0")}-01` } });
    onDone();
  });
  const input = ([k, label, hint]: readonly [keyof Sales, string, string?], required = false) => <Field key={k} label={label} hint={hint} required={required}><input name={k} inputMode="decimal" defaultValue={(value?.[k] as number | null) ?? ""} /></Field>;
  return (
    <Dialog wide title={value ? "Edit sales" : "Enter sales"} onClose={onDone}>
      <form onSubmit={onSubmit} className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-4">
          <Field label="State" required><select name="state" defaultValue={value?.state ?? state ?? ""} key={ref ? "ready" : ""}><Options from={ref?.states ?? {}} blank="Choose" /></select></Field>
          <Field label="Period" required><select value={type} onChange={(e) => setType(e.target.value as Sales["period_type"])}><Options from={{ month: "Month", quarter: "Quarter", year: "Year" }} /></select></Field>
          {type !== "year" && <Field label={type === "month" ? "Month" : "Quarter"} required><select key={type} name="part" defaultValue={type === "month" ? m0 : Math.floor((m0 - 1) / 3) * 3 + 1}>{type === "month" ? MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>) : [1, 2, 3, 4].map((q) => <option key={q} value={q * 3 - 2}>Q{q}</option>)}</select></Field>}
          <Field label="Year" required><input name="year" type="number" min={2015} max={now.getFullYear()} defaultValue={y0} /></Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{MAIN.map((f) => input(f, ["gross_sales", "transactions", "taxable_sales"].includes(f[0])))}</div>
        <fieldset><legend className="mb-2 font-semibold">Where the sales came from</legend><div className="grid gap-4 sm:grid-cols-3">{CHANNEL.map((f) => input(f))}</div></fieldset>
        <details open={!!value && SPLIT.some(([k]) => value[k] != null)}><summary className="font-semibold">Further detail</summary><p className="my-2 text-sm text-soft">Leave a box empty when the figure is unknown. Empty means unknown; 0 means none. Unknown splits can send a state to review.</p><div className="grid gap-4 sm:grid-cols-3">{SPLIT.map((f) => input(f))}</div></details>
        {error && <Notice tone="bad">{error}</Notice>}
        <Button type="submit" kind="primary" busy={busy}>Save sales</Button>
      </form>
    </Dialog>
  );
}

function UploadPanel({ companyId, onDone }: { companyId: string; onDone: () => void }) {
  const [result, setResult] = useState<Batch | null>(null);
  const { busy, error, onSubmit } = useSubmit(async (form) => {
    setResult(null);
    const data = new FormData(form);
    data.set("replace", data.get("replace") ? "true" : "false");
    setResult(await api<Batch>(`/companies/${companyId}/imports`, { body: data }));
    form.reset(); onDone();
  });
  return (
    <Panel title="Upload Excel or CSV" note="Good rows are saved. Rows with a problem are listed so they can be fixed and uploaded again." actions={<><LinkButton small href="/api/import-template/summary"><Download className="size-4" aria-hidden />Summary template</LinkButton><LinkButton small href="/api/import-template/transactions"><Download className="size-4" aria-hidden />Transaction template</LinkButton></>}>
      <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-4">
        <Field label="Sales file" required className="min-w-60 flex-1"><input name="file" type="file" accept=".xlsx,.csv" /></Field>
        <label className="flex min-h-10 items-center gap-2 text-sm"><input type="checkbox" name="replace" className="size-4 accent-brand" />Replace periods already on file</label>
        <Button type="submit" kind="primary" busy={busy}><Upload className="size-4" aria-hidden />Upload</Button>
      </form>
      {error && <Notice tone="bad" className="mt-4">{error}</Notice>}
      {result && <Notice tone={result.rows_error ? "warn" : "good"} className="mt-4">
        <p className="font-semibold">{count(result.rows_ok)} {result.rows_ok === 1 ? "row" : "rows"} saved, {count(result.rows_error)} rejected.</p>
        {result.issues > 0 && <><ul className="mt-1 max-h-52 space-y-0.5 overflow-y-auto">{result.errors.slice(0, 50).map((e, i) => <li key={i}>Row {e.row}{e.level === "warning" && " (saved)"}: {e.message}</li>)}</ul><a className="mt-1 inline-block font-semibold underline" href={`/api/companies/${companyId}/imports/${result.id}/errors`}>Download all {result.issues} issues</a></>}
      </Notice>}
    </Panel>
  );
}

function SalesPage() {
  const { id } = useParams<{ id: string }>();
  const [state, setState] = useState(useSearchParams().get("state") ?? "");
  const [open, setOpen] = useState<Sales | "new" | null>(null);
  const [limit, setLimit] = useState(100);
  const sales = useApi<Sales[]>(`/companies/${id}/sales${state ? `?state=${state}` : ""}`);
  const imports = useApi<Batch[]>(`/companies/${id}/imports`);
  const ref = useReference();
  const edit = useCanEdit();
  const refresh = () => { void sales.reload(); void imports.reload(); };
  return (
    <Page title="Sales data" lead="Enter at least three years where you can. Older periods show when nexus began." actions={edit && <Button kind="primary" onClick={() => setOpen("new")}>Enter sales</Button>}>
      <div className="space-y-5">
        {edit && <UploadPanel companyId={id} onDone={refresh} />}
        <Panel flush title="Sales by state and period" actions={<select aria-label="State" className="field w-auto" value={state} onChange={(e) => { setState(e.target.value); setLimit(100); }}><Options from={ref?.states ?? {}} blank="All states" /></select>}>
          <Ready of={sales}>{(rows) => !rows.length ? <Empty title="No sales entered">{edit && "Upload a file, or enter a period by hand."}</Empty> : <>
            <table className="grid-table"><thead><tr><th>Period</th><th>State</th><th className="num">Gross</th><th className="num">Taxable</th><th className="num">Marketplace</th><th className="num">Transactions</th><th className="num">Tax collected</th><th>Source</th><th /></tr></thead>
              <tbody>{rows.slice(0, limit).map((r) => (
                <tr key={r.id}><td>{period(r.period_start, r.period_end)}</td><td className="font-semibold">{ref?.states[r.state] ?? r.state}</td><td className="num">{money(r.gross_sales)}</td><td className="num">{money(r.taxable_sales)}</td><td className="num">{money(r.marketplace_sales)}</td><td className="num">{count(r.transactions)}</td><td className="num">{money(r.tax_collected, true) || <span className="text-soft">Not given</span>}</td>
                  <td className="text-soft">{{ manual: "Entered", upload: "Uploaded", transactions: "Transactions" }[r.source] ?? r.source}</td>
                  <td className="text-right">{edit && r.source !== "transactions" && <span className="inline-flex flex-wrap justify-end gap-1"><Button small kind="quiet" onClick={() => setOpen(r)}>Edit</Button><ConfirmButton label="Delete" confirm="Delete it" onConfirm={async () => { await api(`/companies/${id}/sales/${r.id}`, { method: "DELETE" }); refresh(); }} /></span>}</td></tr>))}</tbody></table>
            {rows.length > limit && <div className="border-t border-line p-3 text-center"><Button small onClick={() => setLimit(limit + 200)}>Show more ({count(rows.length - limit)} left)</Button></div>}</>}
          </Ready>
        </Panel>
        {!!imports.data?.length && <Panel flush title="Uploads"><table className="grid-table"><thead><tr><th>File</th><th>Uploaded</th><th>Type</th><th className="num">Saved</th><th className="num">Rejected</th><th /></tr></thead>
          <tbody>{imports.data.map((b) => <tr key={b.id}><td className="font-semibold break-all">{b.filename}</td><td>{stamp(b.created_at)}</td><td className="capitalize">{b.kind}</td><td className="num">{count(b.rows_ok)}</td><td className="num">{count(b.rows_error)}</td>
            <td className="text-right"><span className="inline-flex flex-wrap justify-end gap-1">{b.issues > 0 && <LinkButton small kind="quiet" href={`/api/companies/${id}/imports/${b.id}/errors`}>Issues</LinkButton>}{edit && <ConfirmButton label="Undo" confirm="Remove its rows" onConfirm={async () => { await api(`/companies/${id}/imports/${b.id}`, { method: "DELETE" }); refresh(); }} />}</span></td></tr>)}</tbody></table></Panel>}
      </div>
      {open && <SalesDialog companyId={id} value={open === "new" ? undefined : open} state={state} onDone={() => { setOpen(null); refresh(); }} />}
    </Page>
  );
}
export default function Sales_() { return <Suspense><SalesPage /></Suspense>; }
