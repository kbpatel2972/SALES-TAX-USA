"use client";
import { AlertCircle, AlertTriangle, Clock, Info } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useCanEdit } from "@/components/shell";
import { Button, Empty, Page, Panel, Ready, Tabs, cx } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { day } from "@/lib/format";
import type { Alert } from "@/lib/types";

const LOOK = { critical: [AlertCircle, "bg-bad-tint text-bad-ink", "Act now"], serious: [AlertTriangle, "bg-serious-tint text-serious-ink", "Soon"], warning: [Clock, "bg-warn-tint text-warn-ink", "Watch"], info: [Info, "bg-brand-tint text-brand", "For information"] } as const;

export default function Alerts() {
  const { id } = useParams<{ id: string }>();
  const [view, setView] = useState<"open" | "done">("open");
  const list = useApi<Alert[]>(`/companies/${id}/alerts`);
  const edit = useCanEdit();
  return (
    <Page title="Alerts" lead="Worked out from today's data each time this page opens. Alerts appear in the app only; no email is sent.">
      <div className="mb-3"><Tabs label="Show" value={view} onChange={setView} items={{ open: "Open", done: "Acknowledged" }} /></div>
      <Panel flush>
        <Ready of={list}>{(all) => {
          const rows = all.filter((a) => (view === "open") === !a.acknowledged_by);
          return rows.length ? <ul className="divide-y divide-line">{rows.map((a) => {
            const [Icon, tone, word] = LOOK[a.level];
            return (
              <li key={a.key} className="flex flex-wrap items-start gap-3 px-4 py-3 sm:flex-nowrap">
                <span className="mt-0.5 shrink-0 sm:w-36"><span className={cx("inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[13px] font-semibold whitespace-nowrap", tone)}><Icon className="size-3.5" aria-hidden />{word}</span></span>
                <div className="min-w-0 flex-1 basis-full sm:basis-0"><p><Link className="link font-semibold" href={`/clients/${id}/states/${a.state}`}>{a.title}</Link></p><p className="text-sm text-soft">{a.kind}{a.date && `, ${day(a.date)}`}. {a.detail}</p>{a.acknowledged_by && <p className="text-sm text-soft">Acknowledged by {a.acknowledged_by}</p>}</div>
                {edit && <Button small onClick={async () => { await api(`/companies/${id}/alerts/ack`, { body: { key: a.key, acknowledged: !a.acknowledged_by } }); await list.reload(); }}>{a.acknowledged_by ? "Reopen" : "Acknowledge"}</Button>}
              </li>);
          })}</ul> : <Empty title={view === "open" ? "No open alerts" : "Nothing acknowledged yet"} />;
        }}</Ready>
      </Panel>
    </Page>
  );
}
