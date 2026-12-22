"use client";
import { useParams } from "next/navigation";
import { useState } from "react";
import { LinkButton, Notice, Page, Panel, Ready, Tabs } from "@/components/ui";
import { useApi } from "@/lib/api";
import { count, day, money } from "@/lib/format";

type Cell = string | number | null;
interface Report { title: string; company: string; as_of: string; notes: string[]; disclaimer: string; sections: { title: string; columns: string[]; rows: Cell[][]; empty: string }[] }
const KINDS = { management: "Management summary", nexus: "Nexus analysis", registration: "Registration requirements", calendar: "Return calendar", liability: "Tax liability" };
// Money columns are named here because the report sends plain numbers.
const MONEY = /sales|liability|collected|difference|credits|^paid$|net due|amount/i;
const COUNT = /transactions|states|registrations|overdue|payments/i;

const show = (v: Cell, column: string, rowName: Cell) => {
  if (v === null) return "";
  if (typeof v === "number") { const name = column === "Result" ? String(rowName) : column; return MONEY.test(name) && !COUNT.test(name) ? money(v, true) : count(v); }
  return /^\d{4}-\d\d-\d\d$/.test(v) ? day(v) : v;
};

export default function Reports() {
  const { id } = useParams<{ id: string }>();
  const [kind, setKind] = useState<keyof typeof KINDS>("management");
  const data = useApi<Report>(`/companies/${id}/reports/${kind}`);
  const file = (f: string) => `/api/companies/${id}/reports/${kind}?format=${f}`;
  return (
    <Page title="Reports" lead="Built from today's data. The files match what is shown here." actions={<><LinkButton href={file("pdf")} kind="primary">Download PDF</LinkButton><LinkButton href={file("xlsx")}>Download Excel</LinkButton></>}>
      <div className="mb-4"><Tabs label="Report" value={kind} onChange={setKind} items={KINDS} /></div>
      <Ready of={data}>{(r) => (
        <div className="space-y-5">
          <p><b>{r.title}</b> for {r.company}, as of {day(r.as_of)}.</p>
          {r.notes.length > 0 && <Notice tone="warn"><ul className="space-y-0.5">{r.notes.map((n) => <li key={n}>{n}</li>)}</ul></Notice>}
          {r.sections.map((s) => (
            <Panel key={s.title} flush title={s.title}>
              {s.rows.length ? <table className="grid-table mt-1"><thead><tr>{s.columns.map((c, i) => <th key={c} className={typeof s.rows[0][i] === "number" && c !== "Result" ? "num" : ""}>{c}</th>)}</tr></thead>
                <tbody>{s.rows.map((row, i) => <tr key={i}>{row.map((v, n) => { const t = show(v, s.columns[n], row[0]); return <td key={n} className={typeof v === "number" && s.columns[n] !== "Result" ? "num" : t.length > 60 ? "min-w-80" : t.length < 24 ? "whitespace-nowrap" : ""}>{/^https?:/.test(t) ? <a className="link break-all" href={t} target="_blank" rel="noreferrer">{t}</a> : t}</td>; })}</tr>)}</tbody></table>
                : <p className="px-4 pb-4 text-soft">{s.empty}</p>}
            </Panel>))}
          <p className="max-w-[80ch] text-sm text-soft">{r.disclaimer}</p>
        </div>)}
      </Ready>
    </Page>
  );
}
