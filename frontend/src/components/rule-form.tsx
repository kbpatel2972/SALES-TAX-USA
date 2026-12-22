"use client";
import { useState } from "react";
import { api, useReference } from "@/lib/api";
import { today } from "@/lib/format";
import type { Rule } from "@/lib/types";
import { Button, Dialog, Field, Notice, Options, formValues, useSubmit } from "./ui";

type Kind = "number" | "percent" | "text" | "url" | "day" | "check" | "lines" | "monthday" | Record<string, string>;
type Spec = [path: string, label: string, kind: Kind, required?: boolean, hint?: string];

const OPS = { gt: "More than the limit", gte: "At the limit or more" };
const BASIS = { GROSS: "Gross sales", RETAIL: "Retail sales (gross less wholesale and resale)", TAXABLE: "Taxable sales" };
const START = { SAME_DAY: "Same day", NEXT_DAY: "Next day", DAYS: "A number of days later", NTH_MONTH: "First day of a later month", MONTH_BEGINNING_AFTER_DAYS: "First month that begins after a number of days", MONTH_WITHIN_DAYS: "First of the month within a number of days", APRIL_1: "April 1", EARLIER_JAN1_OR_DAYS: "Earlier of January 1 or a number of days" };
const SOURCING = { DESTINATION: "Destination", ORIGIN: "Origin", MIXED: "Mixed" };

const SPECS: Record<string, Spec[]> = {
  ECONOMIC_NEXUS: [
    ["sales", "Sales threshold, $", "number", true], ["sales_op", "Sales test", OPS, true], ["txns", "Transaction threshold", "number", false, "Leave empty if the state has none."], ["txns_op", "Transaction test", { gte: OPS.gte, gt: OPS.gt }, true],
    ["join", "When there are two tests", { OR: "Either is enough", AND: "Both are needed" }], ["period", "Measurement period", {}, true], ["basis", "Sales that count", BASIS, true], ["basis_alt", "Other possible reading", BASIS, false, "If sources disagree. The engine sends a state to review when this changes the answer."],
    ["marketplace", "Marketplace sales", { INCLUDE: "Counted", EXCLUDE: "Left out" }, true], ["goods_only", "Only physical goods count", "check"], ["start.type", "Collection starts", START, true], ["start.days", "Days, if the start uses days", "number"], ["start.n", "Months, if the start uses months", "number"],
    ["register_days", "Days allowed to register", "number"], ["exclusions", "Exclusions, one on each line", "lines"],
  ],
  STATE_RATE: [["rate", "State rate, %", "percent", true], ["uniform", "No general local tax", "check"], ["has_tax", "The state has a general sales tax", "check"]],
  SOURCING: [["intrastate", "Sales within the state", SOURCING, true], ["interstate", "Sales from outside the state", { DESTINATION: "Destination", ORIGIN: "Origin" }, true]],
  TAXABILITY: [["treatment", "Treatment", { YES: "Taxable", NO: "Not taxable", CONDITIONAL: "Conditional" }, true], ["state_rate", "Special state rate, %", "percent", false, "Only if this category has its own rate."]],
  FILING: [
    ["day", "Monthly due day", "day", true, "1 to 31, or LAST for the last day of the month."], ["quarterly_day", "Quarterly due day", "day", true], ["annual", "Annual due date", "monthday", false, "Month and day, such as 1-20."], ["roll", "When the date is not a business day", { NEXT: "Next business day", PRECEDING: "Business day before" }, true],
    ["payment_day", "Payment due day, if different", "number"], ["payment_preceding_business_day", "Electronic payment due the business day before", "check"], ["quarters", "Quarters", { CALENDAR: "Calendar", NY: "New York sales tax quarters" }, true], ["zero_return", "Zero return", { YES: "Required", NO: "Not required", CONFIRM: "Not confirmed" }, true], ["frequency_note", "How frequency is assigned", "text"],
  ],
  PENALTY: [["late_filing", "Late filing", "text", true], ["late_payment", "Late payment", "text", true], ["interest", "Interest", "text", true]],
  AUTHORITY: [["name", "Name", "text"], ["website", "Website", "url"], ["register_url", "Registration page", "url"], ["file_url", "Filing page", "url"], ["pay_url", "Payment page", "url"]],
  PHYSICAL_NEXUS: [["result", "Result", { ESTABLISHED: "Creates nexus", REVIEW: "Needs review", NONE: "No nexus" }, true], ["implication", "Explanation", "text", true], ["info_needed", "Information needed, one on each line", "lines"]],
};
const PARTS = { basis: "Sales that count", marketplace: "Marketplace treatment", start: "Collection start", txns: "Transaction test" };

const read = (o: Record<string, unknown>, path: string): unknown => path.split(".").reduce<unknown>((v, k) => (v as Record<string, unknown> | undefined)?.[k], o);

function initial(value: unknown, kind: Kind): string {
  if (value == null) return "";
  if (kind === "percent") return String(Number((Number(value) * 100).toFixed(4)));
  if (kind === "lines") return (value as string[]).join("\n");
  if (kind === "monthday") return (value as number[]).join("-");
  return String(value);
}

function parse(raw: string | number | null, kind: Kind, label: string): unknown {
  if (kind === "check") return raw === "on";
  if (kind === "lines") return raw ? String(raw).split("\n").map((s) => s.trim()).filter(Boolean) : [];
  if (raw === null) return kind === "text" ? "" : null;
  if (kind === "percent") return (Number(raw) / 100).toFixed(6);
  if (kind === "number") return Number(raw);
  if (kind === "day") return /^last$/i.test(String(raw)) ? "LAST" : Number(raw);
  if (kind === "monthday") { const m = /^(\d{1,2})-(\d{1,2})$/.exec(String(raw)); if (!m) throw new Error(`${label}: use month and day, such as 1-20.`); return [Number(m[1]), Number(m[2])]; }
  return raw;
}

/** Adds a version. The current one stays in the history whatever is entered here. */
export function RuleForm({ rule, onDone }: { rule: Rule; onDone: () => void }) {
  const ref = useReference();
  const specs = SPECS[rule.category];
  const [soft, setSoft] = useState<Record<string, string>>((rule.value.confidence_by_field as Record<string, string>) ?? {});
  const { busy, error, onSubmit } = useSubmit(async (form) => {
    const v = formValues(form);
    const value: Record<string, unknown> = structuredClone(rule.value);
    for (const [path, label, kind] of specs) {
      const got = parse(v[`v.${path}`] ?? null, kind, label);
      const [a, b] = path.split(".");
      if (b) value[a] = { ...(value[a] as object), [b]: got }; else value[a] = got;
    }
    if (rule.category === "ECONOMIC_NEXUS") value.confidence_by_field = soft;
    if (rule.category === "FILING") value.day_overrides ??= {};
    if (rule.category === "TAXABILITY" && value.state_rate == null) delete value.state_rate;
    await api("/rules", { body: { state: rule.state, category: rule.category, key: rule.key, value, effective_from: v.effective_from, effective_to: v.effective_to, confidence: v.confidence, source_name: v.source_name, source_url: v.source_url, source_date: v.source_date, notes: v.notes } });
    onDone();
  });
  const place = ref?.states[rule.state] ?? rule.state;
  const what = rule.key && ref ? ref.categories[rule.key] ?? ref.presence_kinds[rule.key] ?? rule.key : "";
  return (
    <Dialog wide title={`New version: ${place}${what ? `, ${what}` : ""}`} onClose={onDone}>
      <form onSubmit={onSubmit} className="space-y-5">
        <Notice>Version {rule.version} is kept. A later start date closes it the day before; the same start date marks it as corrected.</Notice>
        <div className="grid gap-4 sm:grid-cols-2">
          {specs.map(([path, label, kind, required, hint]) => {
            const name = `v.${path}`, value = read(rule.value, path);
            if (kind === "check") return <label key={path} className="flex min-h-10 items-center gap-2 self-end"><input type="checkbox" name={name} className="size-4 accent-brand" defaultChecked={!!value} />{label}</label>;
            const first = initial(value, kind);
            if (typeof kind === "object") { const list = path === "period" ? ref?.periods ?? {} : kind; return <Field key={path + (ref ? "1" : "")} label={label} hint={hint} required={required}><select name={name} defaultValue={first}><Options from={list} blank={required ? "Choose" : "None"} /></select></Field>; }
            if (kind === "lines" || path === "implication") return <Field key={path} label={label} hint={hint} required={required} className="sm:col-span-2"><textarea name={name} rows={3} defaultValue={first} /></Field>;
            const number = kind === "number" || kind === "percent";
            return <Field key={path} label={label} hint={hint} required={required}><input name={name} type={number ? "number" : kind === "url" ? "url" : "text"} step={number ? "any" : undefined} min={number ? 0 : undefined} defaultValue={first} /></Field>;
          })}
        </div>
        {rule.category === "ECONOMIC_NEXUS" && <fieldset><legend className="text-sm font-semibold">Parts not confirmed on an official page</legend><div className="flex flex-wrap gap-x-5">{Object.entries(PARTS).map(([k, l]) => <label key={k} className="flex min-h-9 items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-brand" checked={k in soft} onChange={() => { const { [k]: old, ...rest } = soft; setSoft(old ? rest : { ...soft, [k]: "SECONDARY" }); }} />{l}</label>)}</div></fieldset>}
        <div className="grid gap-4 border-t border-line pt-5 sm:grid-cols-3">
          <Field label="In force from" required><input name="effective_from" type="date" defaultValue={today()} /></Field>
          <Field label="In force until"><input name="effective_to" type="date" /></Field>
          <Field label="Confidence" required><select name="confidence" defaultValue="VERIFIED"><Options from={{ VERIFIED: "Confirmed on an official page", SECONDARY: "Secondary source", UNVERIFIED: "UNVERIFIED" }} /></select></Field>
          <Field label="Source name"><input name="source_name" maxLength={300} /></Field>
          <Field label="Source link" hint="Needed for a confirmed rule."><input name="source_url" type="url" placeholder="https://" /></Field>
          <Field label="Publication date"><input name="source_date" type="date" /></Field>
          <Field label="Notes" className="sm:col-span-3"><textarea name="notes" rows={2} maxLength={5000} /></Field>
        </div>
        {error && <Notice tone="bad">{error}</Notice>}
        <Button type="submit" kind="primary" busy={busy}>Save new version</Button>
      </form>
    </Dialog>
  );
}
