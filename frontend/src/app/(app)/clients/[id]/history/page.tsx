"use client";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ActivityTable } from "@/components/activity-table";
import { useCanEdit } from "@/components/shell";
import { Status } from "@/components/status";
import { Button, Dialog, Empty, Notice, Page, Panel, Ready } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { day, money, stamp } from "@/lib/format";
import type { Audit, StateResult, Summary } from "@/lib/types";

interface Snapshot { id: number; as_of: string; summary: Summary; created_by: string; created_at: string }

function SnapshotDialog({ path, onClose }: { path: string; onClose: () => void }) {
  const s = useApi<Snapshot & { states: StateResult[] }>(path);
  return (
    <Dialog wide title={s.data ? `Analysis saved ${day(s.data.as_of)}` : "Saved analysis"} onClose={onClose}>
      <Ready of={s}>{(d) => <div className="overflow-x-auto"><table className="grid-table"><thead><tr><th>State</th><th className="num">Relevant sales</th><th className="num">% of threshold</th><th>Status</th></tr></thead>
        <tbody>{d.states.filter((x) => x.status !== "NO NEXUS IDENTIFIED" || x.totals.all_gross > 0).map((x) => <tr key={x.state}><td className="font-semibold">{x.name}</td><td className="num">{money(x.economic.relevant_sales)}</td><td className="num">{x.economic.percent}%</td><td><Status value={x.status} /></td></tr>)}</tbody></table></div>}</Ready>
    </Dialog>
  );
}

export default function History() {
  const { id } = useParams<{ id: string }>();
  const edit = useCanEdit();
  const snaps = useApi<Snapshot[]>(`/companies/${id}/snapshots`);
  const activity = useApi<Audit[]>(edit ? `/companies/${id}/activity` : null);
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState("");
  return (
    <Page title="History" lead="Save the analysis at each review. Saved copies keep the figures and rule versions used that day." actions={edit && <Button kind="primary" onClick={async () => { try { setError(""); await api(`/companies/${id}/snapshots`, { method: "POST" }); await Promise.all([snaps.reload(), activity.reload()]); } catch (e) { setError((e as Error).message); } }}>Save today&apos;s analysis</Button>}>
      <div className="space-y-5">
        {error && <Notice tone="bad">{error}</Notice>}
        <Panel flush title="Saved analyses"><Ready of={snaps}>{(rows) => rows.length ? <table className="grid-table"><thead><tr><th>Date</th><th className="num">Economic nexus</th><th className="num">Physical nexus</th><th className="num">To register</th><th className="num">In review</th><th>Saved by</th><th /></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.id}><td className="font-semibold">{day(r.as_of)}</td><td className="num">{r.summary.economic}</td><td className="num">{r.summary.physical}</td><td className="num">{r.summary.registration_required}</td><td className="num">{r.summary.review}</td><td>{r.created_by}, {stamp(r.created_at)}</td><td><Button small onClick={() => setOpen(r.id)}>Open</Button></td></tr>)}</tbody></table> : <Empty title="No analysis saved yet" />}</Ready></Panel>
        {edit && <Panel flush title="Activity"><Ready of={activity}>{(rows) => <ActivityTable rows={rows} />}</Ready></Panel>}
      </div>
      {open !== null && <SnapshotDialog path={`/companies/${id}/snapshots/${open}`} onClose={() => setOpen(null)} />}
    </Page>
  );
}
