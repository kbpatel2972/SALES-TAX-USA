"use client";
import { useState, type FormEvent } from "react";
import { useReference } from "@/lib/api";
import type { Company, Presence } from "@/lib/types";
import { Button, ConfirmButton, Field, Loading, Notice, Options, Panel, formValues } from "./ui";

export type PresenceDraft = Omit<Presence, "id">;

export function PresenceFields({ value }: { value?: PresenceDraft }) {
  const ref = useReference();
  if (!ref) return null;
  return (
    <>
      <Field label="Type of presence" required><select name="kind" defaultValue={value?.kind ?? ""}><Options from={ref.presence_kinds} blank="Choose" /></select></Field>
      <Field label="State" required><select name="state" defaultValue={value?.state ?? ""}><Options from={ref.states} blank="Choose" /></select></Field>
      <Field label="Start date"><input name="start_date" type="date" defaultValue={value?.start_date ?? ""} /></Field>
      <Field label="End date" hint="Leave empty if it is still there."><input name="end_date" type="date" defaultValue={value?.end_date ?? ""} /></Field>
      <Field label="Days a year" hint="For trade shows, visits and short stays."><input name="days_per_year" type="number" min={0} max={366} defaultValue={value?.days_per_year ?? ""} /></Field>
      <Field label="Nature of the presence" className="sm:col-span-2"><textarea name="details" rows={2} maxLength={2000} placeholder="For example: one remote sales employee in Austin" defaultValue={value?.details ?? ""} /></Field>
    </>
  );
}

const NUMBERS = ["days_per_year"];
export const presenceValues = (form: HTMLFormElement) => formValues(form, NUMBERS) as unknown as PresenceDraft;

/** Used to add a client and to edit one. Presence is collected here only when adding; the profile page manages it afterwards. */
export function CompanyForm({ company, onSave }: { company?: Company; onSave: (body: Record<string, unknown>) => Promise<void> }) {
  const ref = useReference();
  const [categories, setCategories] = useState(new Set(company?.categories));
  const [levels, setLevels] = useState((company?.alert_levels ?? [50, 75, 90, 100]).join(", "));
  const [presences, setPresences] = useState<PresenceDraft[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ tone: "bad" | "good"; text: string } | null>(null);
  if (!ref) return <Loading />;
  const v = (k: keyof Company) => (company?.[k] as string | null | undefined) ?? "";

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const alert_levels = [...new Set(levels.split(/[\s,%]+/).filter(Boolean).map(Number))].sort((a, b) => a - b);
    if (!alert_levels.length || alert_levels.some((n) => !Number.isInteger(n) || n < 1 || n > 100)) return setMessage({ tone: "bad", text: "Alert levels must be whole numbers from 1 to 100, separated by commas." });
    const body = { ...formValues(e.currentTarget), categories: [...categories], alert_levels };
    setBusy(true); setMessage(null);
    try {
      await onSave(company ? { ...body, archived: company.archived } : { ...body, presences });
      if (company) setMessage({ tone: "good", text: "Profile saved." });
    } catch (err) { setMessage({ tone: "bad", text: (err as Error).message }); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-5">
      <form id="company" onSubmit={submit} className="space-y-5">
        <Panel title="Company">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Field label="Legal name" required><input name="legal_name" maxLength={300} defaultValue={v("legal_name")} /></Field>
            <Field label="Trade name (DBA)"><input name="dba" maxLength={300} defaultValue={v("dba")} /></Field>
            <Field label="Entity type" required><select name="entity_type" defaultValue={v("entity_type")}><Options from={ref.entity_types} blank="Choose" /></select></Field>
            <Field label="EIN" hint="Format 12-3456789"><input name="ein" inputMode="numeric" pattern="\d{2}-\d{7}" defaultValue={v("ein")} /></Field>
            <Field label="State of formation"><select name="formation_state" defaultValue={v("formation_state")}><Options from={ref.states} blank="Not set" /></select></Field>
            <Field label="Formation date"><input name="formation_date" type="date" defaultValue={v("formation_date")} /></Field>
            <Field label="Business start date"><input name="start_date" type="date" defaultValue={v("start_date")} /></Field>
            <Field label="Accounting year-end" hint="Month and day, such as 12-31"><input name="year_end" pattern="\d{2}-\d{2}" defaultValue={company ? v("year_end") : "12-31"} /></Field>
            <Field label="Website"><input name="website" maxLength={300} defaultValue={v("website")} /></Field>
          </div>
        </Panel>
        <Panel title="Primary address and contact">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Street address" className="sm:col-span-2 lg:col-span-4"><input name="address" maxLength={300} defaultValue={v("address")} /></Field>
            <Field label="City" className="lg:col-span-2"><input name="city" maxLength={120} defaultValue={v("city")} /></Field>
            <Field label="State" required><select name="state" defaultValue={v("state")}><Options from={ref.states} blank="Choose" /></select></Field>
            <Field label="ZIP code"><input name="zip" inputMode="numeric" pattern="\d{5}(-\d{4})?" defaultValue={v("zip")} /></Field>
            <Field label="Contact person" className="lg:col-span-2"><input name="contact_name" maxLength={200} defaultValue={v("contact_name")} /></Field>
            <Field label="Contact email"><input name="contact_email" type="email" defaultValue={v("contact_email")} /></Field>
            <Field label="Contact phone"><input name="contact_phone" type="tel" maxLength={40} defaultValue={v("contact_phone")} /></Field>
          </div>
        </Panel>
        <Panel title="What the company sells" note="Some states count only goods toward the threshold, so this affects the nexus result.">
          <fieldset><legend className="sr-only">Products and services</legend><div className="grid gap-x-4 sm:grid-cols-2 lg:grid-cols-3">
            {Object.entries(ref.categories).map(([k, l]) => <label key={k} className="flex min-h-9 items-center gap-2"><input type="checkbox" className="size-4 accent-brand" checked={categories.has(k)} onChange={() => { const n = new Set(categories); if (!n.delete(k)) n.add(k); setCategories(n); }} />{l}</label>)}
          </div></fieldset>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <Field label="Nature of business"><textarea name="nature" rows={2} maxLength={5000} defaultValue={v("nature")} /></Field>
            <Field label="Threshold alert levels" required hint="Percent of the nexus threshold that triggers an alert."><input value={levels} onChange={(e) => setLevels(e.target.value)} /></Field>
          </div>
        </Panel>
      </form>

      {!company && <Panel title="Physical presence" note="Offices, staff, stock and visits in any state, including the home state. Each one is tested separately from sales.">
        {presences.length > 0 && <ul className="mb-4 divide-y divide-line border-y border-line">{presences.map((p, i) => <li key={i} className="flex items-center justify-between gap-3 py-2"><span><b className="font-semibold">{ref.presence_kinds[p.kind]}</b> in {ref.states[p.state]}{p.start_date && ` from ${p.start_date}`}</span><ConfirmButton label="Remove" confirm="Remove it" onConfirm={async () => setPresences(presences.filter((_, n) => n !== i))} /></li>)}</ul>}
        <form className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" onSubmit={(e) => { e.preventDefault(); setPresences([...presences, presenceValues(e.currentTarget)]); e.currentTarget.reset(); }}>
          <PresenceFields /><div className="flex items-end"><Button type="submit">Add this presence</Button></div>
        </form>
      </Panel>}

      {message && <Notice tone={message.tone}>{message.text}</Notice>}
      <Button type="submit" form="company" kind="primary" busy={busy}>{company ? "Save profile" : "Create client"}</Button>
    </div>
  );
}
