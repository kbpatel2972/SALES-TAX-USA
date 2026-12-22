"use client";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useCanEdit } from "@/components/shell";
import { Status } from "@/components/status";
import { Button, ConfirmButton, Dialog, Empty, Field, Notice, Official, Options, Page, Panel, Ready, Tabs, formValues, useSubmit } from "@/components/ui";
import { api, useApi, useReference } from "@/lib/api";
import { day, pct, stamp } from "@/lib/format";
import type { Analysis, Doc, Registration, StateResult } from "@/lib/types";

const CHECKLIST = ["EIN confirmation letter", "Formation documents", "Owner and officer details", "Bank account details", "NAICS code and business description", "Date of first sale in the state", "Expected monthly sales", "State login created", "Application confirmation saved", "Permit saved"];
const DATES: [keyof Registration, string, string?][] = [["application_date", "Application date"], ["approval_date", "Approval date"], ["effective_date", "Effective registration date"], ["collection_started", "Collection started on"], ["first_return_due", "First return due"], ["cancelled_date", "Cancelled on"]];

function RegistrationDialog({ companyId, state, reg, onClose }: { companyId: string; state: StateResult; reg?: Registration; onClose: () => void }) {
  const ref = useReference();
  const edit = useCanEdit();
  const docs = useApi<Doc[]>(`/companies/${companyId}/documents`);
  const [checks, setChecks] = useState<Record<string, boolean>>(reg?.checklist ?? {});
  const [docError, setDocError] = useState("");
  const { busy, error, onSubmit } = useSubmit(async (form) => {
    const { average_local_rate: local, ...rest } = formValues(form, ["average_local_rate"]);
    await api(`/companies/${companyId}/registrations/${state.state}`, { method: "PUT", body: { ...rest, average_local_rate: local == null ? null : Number((Number(local) / 100).toFixed(6)), checklist: checks } });
    onClose();
  });
  const v = (k: keyof Registration) => (reg?.[k] as string | null | undefined) ?? "";
  const mine = docs.data?.filter((d) => d.state === state.state) ?? [];
  return (
    <Dialog wide title={`${state.name} registration`} onClose={onClose}>
      <div className="mb-5 space-y-2">
        <p>{state.registration_reasons.join(" ") || "No nexus has been identified here on the data entered."}</p>
        <p>{state.collection_text}</p>
        <p>Register with: <Official href={state.authority_links.register_url}>{state.authority ?? "State tax authority"}</Official></p>
      </div>
      <form onSubmit={onSubmit}>
        <fieldset disabled={!edit} className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Status" required><select name="status" key={ref ? "ready" : ""} defaultValue={reg?.status ?? (state.registration_required === "YES" ? "Required" : "Not Started")}><Options from={ref?.registration_statuses ?? []} /></select></Field>
            <Field label="Reference number"><input name="reference" maxLength={120} defaultValue={v("reference")} /></Field>
            <Field label="Permit number"><input name="permit_number" maxLength={120} defaultValue={v("permit_number")} /></Field>
            {DATES.map(([k, l]) => <Field key={k} label={l}><input name={k} type="date" defaultValue={v(k)} /></Field>)}
            <Field label="Filing frequency" hint="As assigned by the state."><select name="filing_frequency" key={ref ? "f" : ""} defaultValue={v("filing_frequency")}><Options from={ref?.frequencies ?? []} blank="Not known" /></select></Field>
            <Field label="Average local rate, %" hint="Added to the state rate when estimating liability."><input name="average_local_rate" type="number" step="0.001" min={0} max={20} defaultValue={reg?.average_local_rate != null ? Number((reg.average_local_rate * 100).toFixed(4)) : ""} /></Field>
          </div>
          <fieldset><legend className="mb-1 font-semibold">Document checklist</legend><div className="grid gap-x-4 sm:grid-cols-2">{CHECKLIST.map((c) => <label key={c} className="flex min-h-8 items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-brand" checked={!!checks[c]} onChange={(e) => setChecks({ ...checks, [c]: e.target.checked })} />{c}</label>)}</div></fieldset>
          <Field label="Notes"><textarea name="notes" rows={3} maxLength={5000} defaultValue={v("notes")} /></Field>
          {error && <Notice tone="bad">{error}</Notice>}
          {edit && <Button type="submit" kind="primary" busy={busy}>Save registration</Button>}
        </fieldset>
      </form>
      <section className="mt-6 border-t border-line pt-4">
        <h3 className="font-semibold">Documents</h3>
        {mine.length > 0 ? <ul className="my-2 divide-y divide-line">{mine.map((d) => <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 py-1.5"><span className="min-w-0"><a className="link break-all" href={`/api/companies/${companyId}/documents/${d.id}`}>{d.filename}</a> <span className="text-sm text-soft">{Math.max(1, Math.round(d.size / 1024))} KB, {stamp(d.created_at)}</span></span>{edit && <ConfirmButton label="Delete" confirm="Delete file" onConfirm={async () => { await api(`/companies/${companyId}/documents/${d.id}`, { method: "DELETE" }); await docs.reload(); }} />}</li>)}</ul> : <p className="my-2 text-soft">No files for {state.name} yet.</p>}
        {edit && <label className="mt-1 block"><span className="mb-1 block text-sm font-semibold">Add a file</span><input type="file" className="field" accept=".pdf,.png,.jpg,.jpeg,.docx,.xlsx,.csv,.txt" onChange={async (e) => {
          const input = e.currentTarget, file = input.files?.[0];
          if (!file) return;
          const data = new FormData(); data.set("file", file); data.set("state", state.state);
          try { setDocError(""); await api(`/companies/${companyId}/documents`, { body: data }); await docs.reload(); } catch (err) { setDocError((err as Error).message); }
          input.value = "";
        }} /></label>}
        {docError && <Notice tone="bad" className="mt-2">{docError}</Notice>}
      </section>
    </Dialog>
  );
}

function Registrations() {
  const { id } = useParams<{ id: string }>();
  const params = useSearchParams();
  const [view, setView] = useState<"open" | "done" | "all">("open");
  const [open, setOpen] = useState(params.get("state"));
  const analysis = useApi<Analysis>(`/companies/${id}/analysis`);
  const regs = useApi<Registration[]>(`/companies/${id}/registrations`);
  const edit = useCanEdit();
  const close = () => { setOpen(null); void regs.reload(); void analysis.reload(); };
  return (
    <Page title="Registrations" lead="Nexus, the duty to register, the permit and the start of collection are separate steps. Each is tracked on its own.">
      <div className="mb-3"><Tabs label="Show" value={view} onChange={setView} items={{ open: "Needs attention", done: "Registered", all: "All states" }} /></div>
      <Panel flush>
        <Ready of={analysis}>{(a) => {
          const by = new Map(regs.data?.map((r) => [r.state, r]));
          const rows = a.states.filter((s) => view === "all" || (view === "done" ? s.registered : !s.registered && (s.registration_required !== "NO" || (by.has(s.state) && by.get(s.state)!.status !== "Not Started"))));
          const target = a.states.find((s) => s.state === open);
          return <>
            {!rows.length ? <Empty title={view === "done" ? "No completed registrations" : "Nothing needs attention"}>{view === "open" && "No state requires registration on the data entered."}</Empty> : (
              <table className="grid-table"><thead><tr><th>State</th><th>Required</th><th>Why</th><th>Register by</th><th>Collect from</th><th>Status</th>{view !== "open" && <><th>Permit</th><th>Frequency</th></>}<th>Authority</th><th /></tr></thead>
                <tbody>{rows.map((s) => { const r = by.get(s.state); return (
                  <tr key={s.state}><td className="font-semibold">{s.name}</td><td><Status value={s.registration_required} /></td><td className="min-w-64 max-w-md text-sm">{[...s.registration_reasons, ...s.review_points].slice(0, 2).join(" ") || <span className="text-soft">No nexus identified</span>}</td><td className="whitespace-nowrap">{day(s.register_by)}</td><td className="whitespace-nowrap">{day(s.collect_from)}</td>
                    <td><Status value={s.registration_status} /><span className="block text-sm text-soft">{s.stage}</span></td>{view !== "open" && <><td>{s.permit_number}</td><td>{r?.filing_frequency}{r?.average_local_rate != null && <span className="block text-sm text-soft">Local {pct(r.average_local_rate)}</span>}</td></>}
                    <td className="min-w-44"><Official href={s.authority_links.register_url}>{s.authority ?? "Tax authority"}</Official></td><td><Button small onClick={() => setOpen(s.state)}>{edit ? "Update" : "View"}</Button></td></tr>); })}</tbody></table>)}
            {target && regs.data && <RegistrationDialog companyId={id} state={target} reg={by.get(target.state)} onClose={close} />}
          </>;
        }}</Ready>
      </Panel>
    </Page>
  );
}
export default function RegistrationsPage() { return <Suspense><Registrations /></Suspense>; }
