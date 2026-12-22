"use client";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { CompanyForm, PresenceFields, presenceValues } from "@/components/company-form";
import { useCanEdit } from "@/components/shell";
import { Button, ConfirmButton, Dialog, Field, Notice, Options, Page, Panel, Ready, formValues, useSubmit } from "@/components/ui";
import { api, useApi, useReference } from "@/lib/api";
import { day } from "@/lib/format";
import type { Company, Presence } from "@/lib/types";

function PresenceDialog({ path, value, onDone }: { path: string; value?: Presence; onDone: () => void }) {
  const { busy, error, onSubmit } = useSubmit(async (form) => { await api(value ? `${path}/${value.id}` : path, { method: value ? "PUT" : "POST", body: presenceValues(form) }); onDone(); });
  return <Dialog title={value ? "Edit presence" : "Add presence"} onClose={onDone}><form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2"><PresenceFields value={value} />{error && <Notice tone="bad" className="sm:col-span-2">{error}</Notice>}<Button type="submit" kind="primary" busy={busy}>Save</Button></form></Dialog>;
}

function LocationDialog({ path, onDone }: { path: string; onDone: () => void }) {
  const ref = useReference();
  const { busy, error, onSubmit } = useSubmit(async (form) => { await api(path, { body: formValues(form) }); onDone(); });
  return (
    <Dialog title="Add shipping location" onClose={onDone}>
      <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2">
        <Field label="Name" required><input name="label" maxLength={120} placeholder="Reno warehouse" /></Field>
        <Field label="Type" required><select name="kind"><Options from={{ warehouse: "Warehouse", office: "Office", store: "Store", other: "Other" }} /></select></Field>
        <Field label="Street address" className="sm:col-span-2"><input name="address" /></Field>
        <Field label="City"><input name="city" /></Field>
        <Field label="State" required><select name="state" defaultValue=""><Options from={ref?.states ?? {}} blank="Choose" /></select></Field>
        <Field label="ZIP code"><input name="zip" pattern="\d{5}(-\d{4})?" /></Field>
        {error && <Notice tone="bad" className="sm:col-span-2">{error}</Notice>}
        <div className="sm:col-span-2"><Button type="submit" kind="primary" busy={busy}>Save</Button></div>
      </form>
    </Dialog>
  );
}

export default function Profile() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const company = useApi<Company>(`/companies/${id}`);
  const ref = useReference();
  const edit = useCanEdit();
  const [open, setOpen] = useState<Presence | "presence" | "location" | null>(null);
  const done = () => { setOpen(null); void company.reload(); };
  return (
    <Page title="Company profile">
      <Ready of={company}>{(c) => (
        <div className="space-y-5">
          <Panel flush title="Physical presence" note="Tested on its own, separately from sales." actions={edit && <Button small onClick={() => setOpen("presence")}>Add presence</Button>}>
            {c.presences.length ? <table className="grid-table"><thead><tr><th>State</th><th>Type</th><th>Start</th><th>End</th><th>Nature</th><th /></tr></thead><tbody>{c.presences.map((p) => (
              <tr key={p.id}><td className="font-semibold">{ref?.states[p.state] ?? p.state}</td><td>{ref?.presence_kinds[p.kind] ?? p.kind}</td><td>{day(p.start_date) || <span className="text-soft">Not set</span>}</td><td>{day(p.end_date) || "Current"}</td><td className="max-w-sm">{p.details}{p.days_per_year != null && ` (${p.days_per_year} days a year)`}</td>
                <td className="text-right">{edit && <span className="inline-flex flex-wrap justify-end gap-1"><Button small kind="quiet" onClick={() => setOpen(p)}>Edit</Button><ConfirmButton label="Remove" confirm="Remove it" onConfirm={async () => { await api(`/companies/${id}/presences/${p.id}`, { method: "DELETE" }); done(); }} /></span>}</td></tr>))}</tbody></table>
              : <p className="px-4 pb-4 text-soft">Nothing recorded. Add the home office, staff, stock and regular visits in any state.</p>}
          </Panel>
          <Panel flush title="Shipping locations" note="Used by the rate calculator where tax follows the seller's shipping location." actions={edit && <Button small onClick={() => setOpen("location")}>Add location</Button>}>
            <table className="grid-table"><thead><tr><th>Name</th><th>Type</th><th>Address</th><th /></tr></thead><tbody>{c.locations.map((l) => <tr key={l.id}><td className="font-semibold">{l.label}</td><td className="capitalize">{l.kind}</td><td>{[l.address, l.city, l.state, l.zip].filter(Boolean).join(", ")}</td><td className="text-right">{edit && <ConfirmButton label="Remove" confirm="Remove it" onConfirm={async () => { await api(`/companies/${id}/locations/${l.id}`, { method: "DELETE" }); done(); }} />}</td></tr>)}</tbody></table>
          </Panel>
          {edit ? <>
            <CompanyForm key={c.id} company={c} onSave={async (body) => { await api(`/companies/${id}`, { method: "PUT", body }); await company.reload(); }} />
            <Panel title={c.archived ? "Restore this client" : "Archive this client"} note="Archiving hides the client from the list and keeps all of its records.">
              <Button onClick={async () => { const { id: _, presences, locations, created_at, ...rest } = c as Company & { created_at: string }; await api(`/companies/${id}`, { method: "PUT", body: { ...rest, archived: !c.archived } }); router.push("/"); }}>{c.archived ? "Restore" : "Archive"}</Button>
            </Panel></> : <Notice>Ask your accountant to change the company details.</Notice>}
          {open === "location" ? <LocationDialog path={`/companies/${id}/locations`} onDone={done} /> : open && <PresenceDialog path={`/companies/${id}/presences`} value={open === "presence" ? undefined : open} onDone={done} />}
        </div>)}
      </Ready>
    </Page>
  );
}
