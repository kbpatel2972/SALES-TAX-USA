"use client";
import { Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useCanEdit } from "@/components/shell";
import { Status } from "@/components/status";
import { Empty, LinkButton, Page, Panel, Ready, Tabs } from "@/components/ui";
import { useApi } from "@/lib/api";
import { day, money } from "@/lib/format";
import type { Summary } from "@/lib/types";

interface Row { id: number; legal_name: string; dba: string | null; entity_type: string; state: string; summary: Summary; overdue: number; next_due: string | null }

export default function Clients() {
  const [view, setView] = useState<"active" | "archived">("active");
  const [q, setQ] = useState("");
  const list = useApi<Row[]>(`/companies?archived=${view === "archived"}`);
  const edit = useCanEdit();
  return (
    <Page title="Clients" lead="Every client's position today, worked out from the sales, presence and registrations on file."
      actions={edit && <LinkButton href="/clients/new" kind="primary"><Plus className="size-4" aria-hidden />Add client</LinkButton>}>
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <input type="search" aria-label="Search clients" placeholder="Search clients" value={q} onChange={(e) => setQ(e.target.value)} className="field max-w-xs" />
        <Tabs label="Show" value={view} onChange={setView} items={{ active: "Active", archived: "Archived" }} />
      </div>
      <Panel flush>
        <Ready of={list}>{(rows) => {
          const hits = rows.filter((r) => `${r.legal_name} ${r.dba ?? ""}`.toLowerCase().includes(q.toLowerCase()));
          if (!hits.length) return <Empty title={rows.length ? "No client matches" : view === "active" ? "No clients yet" : "Nothing archived"}>{!rows.length && view === "active" && edit && "Add a client, then upload its sales to see where it has nexus."}</Empty>;
          return (
            <table className="grid-table">
              <thead><tr><th>Client</th><th className="num">Sales, 12 months</th><th className="num">Nexus states</th><th className="num">To register</th><th className="num">In review</th><th className="num">Approaching</th><th>Returns</th></tr></thead>
              <tbody>{hits.map((r) => (
                <tr key={r.id}>
                  <td><Link href={`/clients/${r.id}`} className="link font-semibold">{r.legal_name}</Link><span className="block text-soft">{r.entity_type}, {r.state}</span></td>
                  <td className="num">{money(r.summary.total_sales)}</td>
                  <td className="num">{r.summary.economic} economic, {r.summary.physical} physical</td>
                  <td className="num">{r.summary.registration_required || <span className="text-soft">0</span>}</td>
                  <td className="num">{r.summary.review || <span className="text-soft">0</span>}</td>
                  <td className="num">{r.summary.approaching || <span className="text-soft">0</span>}</td>
                  <td>{r.overdue ? <Status value="Overdue" label={`${r.overdue} overdue`} /> : r.next_due ? `Next due ${day(r.next_due)}` : <span className="text-soft">None scheduled</span>}</td>
                </tr>))}
              </tbody>
            </table>);
        }}</Ready>
      </Panel>
    </Page>
  );
}
