"use client";
import { AlertTriangle, CheckCircle2, ExternalLink, Info, Loader2, X } from "lucide-react";
import Link from "next/link";
import { cloneElement, useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type FormEvent, type ReactElement, type ReactNode } from "react";
import type { Confidence, RuleRef } from "@/lib/types";
import { day } from "@/lib/format";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

const BUTTON = {
  primary: "bg-brand text-brand-ink hover:opacity-90",
  plain: "border border-line bg-panel text-ink hover:bg-sunken",
  quiet: "text-brand hover:bg-brand-tint",
  danger: "border border-bad/40 bg-panel text-bad-ink hover:bg-bad-tint",
};
type Kind = keyof typeof BUTTON;
const buttonClass = (kind: Kind, small?: boolean) =>
  cx("inline-flex items-center justify-center gap-1.5 rounded-md font-semibold whitespace-nowrap transition disabled:opacity-50", small ? "min-h-8 px-2.5 text-sm" : "min-h-10 px-4", BUTTON[kind]);

export function Button({ kind = "plain", small, busy, children, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: Kind; small?: boolean; busy?: boolean }) {
  return (
    <button type="button" {...rest} disabled={rest.disabled || busy} className={cx(buttonClass(kind, small), className)}>
      {busy && <Loader2 className="size-4 animate-spin" aria-hidden />}{children}
    </button>
  );
}
export function LinkButton({ href, kind = "plain", small, children }: { href: string; kind?: Kind; small?: boolean; children: ReactNode }) {
  return href.startsWith("/api/")
    ? <a href={href} className={buttonClass(kind, small)}>{children}</a>
    : <Link href={href} className={buttonClass(kind, small)}>{children}</Link>;
}

export function Page({ title, lead, actions, children }: { title: ReactNode; lead?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  useEffect(() => { if (typeof title === "string") document.title = `${title} | Sales tax compliance`; }, [title]);
  return (
    <div className="mx-auto w-full max-w-[1320px] px-4 py-6 sm:px-6 lg:px-8">
      <header className="mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
          {lead && <p className="mt-1 max-w-[70ch] text-soft">{lead}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  );
}

export function Panel({ title, note, actions, children, flush }: { title?: ReactNode; note?: ReactNode; actions?: ReactNode; children: ReactNode; flush?: boolean }) {
  return (
    <section className="min-w-0 rounded-lg border border-line bg-panel">
      {(title || actions) && (
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 pt-3.5 pb-1">
          <div><h2 className="font-semibold">{title}</h2>{note && <p className="text-sm text-soft">{note}</p>}</div>
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </div>
      )}
      <div className={flush ? "overflow-x-auto" : "px-4 pt-2 pb-4"}>{children}</div>
    </section>
  );
}

const NOTICE = {
  info: ["bg-brand-tint", Info], good: ["bg-good-tint text-good-ink", CheckCircle2], warn: ["bg-warn-tint text-warn-ink", AlertTriangle], bad: ["bg-bad-tint text-bad-ink", AlertTriangle],
} as const;
export function Notice({ tone = "info", children, className }: { tone?: keyof typeof NOTICE; children: ReactNode; className?: string }) {
  const [style, Icon] = NOTICE[tone];
  return (
    <div role={tone === "bad" ? "alert" : "status"} className={cx("flex gap-2.5 rounded-md px-3 py-2.5 text-sm", style, className)}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden /><div className="min-w-0">{children}</div>
    </div>
  );
}

export function Loading() { return <div className="flex items-center gap-2 p-8 text-soft" role="status"><Loader2 className="size-4 animate-spin" aria-hidden />Loading</div>; }
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="px-4 py-10 text-center"><p className="font-semibold">{title}</p>{children && <div className="mx-auto mt-1 max-w-md text-soft">{children}</div>}</div>;
}
/** Shows loading and error states until the data arrives. */
export function Ready<T>({ of, children }: { of: { data?: T; error?: string; reload: () => void }; children: (data: T) => ReactNode }) {
  if (of.data !== undefined) return <>{children(of.data)}</>;
  if (of.error) return <Notice tone="bad"><p>{of.error}</p><button className="mt-1 font-semibold underline" onClick={of.reload}>Try again</button></Notice>;
  return <Loading />;
}

export function Field({ label, hint, required, children, className }: { label: string; hint?: ReactNode; required?: boolean; children: ReactElement<Record<string, unknown>>; className?: string }) {
  const id = useId();
  return (
    <div className={cx("min-w-0", className)}>
      <label htmlFor={id} className="mb-1 block text-sm font-semibold">{label}{!required && <span className="font-normal text-soft"> (optional)</span>}</label>
      {cloneElement(children, { id, required, "aria-describedby": hint ? `${id}-hint` : undefined, className: cx("field", children.props.className as string) })}
      {hint && <p id={`${id}-hint`} className="mt-1 text-sm text-soft">{hint}</p>}
    </div>
  );
}

export function Options({ from, blank }: { from: Record<string, string> | string[]; blank?: string }) {
  const list = Array.isArray(from) ? from.map((v) => [v, v]) : Object.entries(from);
  return <>{blank !== undefined && <option value="">{blank}</option>}{list.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</>;
}

/** Reads a form into an object. Empty fields become null so the server can tell "unknown" from zero. */
export function formValues(form: HTMLFormElement, numbers: string[] = []): Record<string, string | number | null> {
  const out: Record<string, string | number | null> = {};
  for (const [k, v] of new FormData(form)) {
    if (typeof v !== "string") continue;
    const s = v.trim();
    out[k] = s === "" ? null : numbers.includes(k) ? Number(s.replace(/[$,]/g, "")) : s;
  }
  return out;
}

export function useSubmit(action: (form: HTMLFormElement) => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const onSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    setBusy(true); setError("");
    try { await action(form); } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  };
  return { busy, error, onSubmit };
}

export function Dialog({ title, onClose, wide, children }: { title: string; onClose: () => void; wide?: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const head = useId();
  useEffect(() => { const d = ref.current; if (d && !d.open) d.showModal(); }, []);
  return (
    <dialog ref={ref} aria-labelledby={head} onClose={onClose} className={cx("m-auto max-h-[92dvh] w-[calc(100vw-24px)] overflow-y-auto rounded-xl border border-line bg-panel p-0 text-ink shadow-2xl backdrop:bg-black/45", wide ? "max-w-3xl" : "max-w-lg")}>
      <div className="sticky top-0 z-10 flex items-center justify-between border-b border-line bg-panel px-5 py-3">
        <h2 id={head} className="text-lg font-bold">{title}</h2>
        <button type="button" aria-label="Close" onClick={() => ref.current?.close()} className="grid size-9 place-items-center rounded-md hover:bg-sunken"><X className="size-5" aria-hidden /></button>
      </div>
      <div className="p-5">{children}</div>
    </dialog>
  );
}

/** A delete button that asks once, in place. */
export function ConfirmButton({ label, confirm, onConfirm, small = true }: { label: string; confirm: string; onConfirm: () => Promise<void>; small?: boolean }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (!asking) return <Button small={small} kind="quiet" onClick={() => setAsking(true)}>{label}</Button>;
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <Button small={small} kind="danger" busy={busy} onClick={async () => { setBusy(true); try { await onConfirm(); setAsking(false); } catch (e) { setError((e as Error).message); } finally { setBusy(false); } }}>{confirm}</Button>
      <Button small={small} kind="quiet" onClick={() => { setAsking(false); setError(""); }}>Keep</Button>
      {error && <span className="text-sm text-bad-ink">{error}</span>}
    </span>
  );
}

const CONF: Record<Confidence, [string, string]> = {
  VERIFIED: ["Confirmed", "bg-good-tint text-good-ink"], SECONDARY: ["Secondary source", "bg-warn-tint text-warn-ink"], UNVERIFIED: ["UNVERIFIED", "bg-bad-tint text-bad-ink"],
};
export function ConfidenceTag({ level }: { level: Confidence }) {
  const [text, style] = CONF[level];
  return <span className={cx("inline-block rounded px-1.5 py-0.5 text-xs font-semibold whitespace-nowrap", style)}>{text}</span>;
}

export function Official({ href, children }: { href: string | null | undefined; children: ReactNode }) {
  if (!href) return <span className="text-soft">Not verified yet</span>;
  return <a className="link inline-flex items-center gap-1" href={href} target="_blank" rel="noreferrer">{children}<ExternalLink className="size-3.5 shrink-0" aria-hidden /></a>;
}

export function SourceLine({ rule }: { rule: RuleRef | null }) {
  if (!rule) return <p className="text-sm text-soft">No rule is on file. An administrator needs to add one.</p>;
  return (
    <div className="text-sm text-soft">
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <ConfidenceTag level={rule.confidence} />
        {rule.source_url ? <Official href={rule.source_url}>{rule.source_name ?? "Source"}</Official> : <span>{rule.source_name ?? "No source on file"}</span>}
        <span>Version {rule.version}, applied to dates from {day(rule.effective_from)}{rule.effective_to ? ` to ${day(rule.effective_to)}` : ""}.</span>
        {rule.verified_on && <span>Last checked {day(rule.verified_on)}.</span>}
        <span>{rule.signed_off_by ? `Signed off by ${rule.signed_off_by}.` : "Not signed off by a professional yet."}</span>
      </p>
      {rule.notes && <p className="mt-1">{rule.notes}</p>}
    </div>
  );
}

export function Tabs<T extends string>({ value, onChange, items, label }: { value: T; onChange: (v: T) => void; items: Record<T, string>; label: string }) {
  return (
    <div role="group" aria-label={label} className="flex w-fit max-w-full gap-1 overflow-x-auto rounded-lg bg-sunken p-1">
      {(Object.entries(items) as [T, string][]).map(([k, l]) => (
        <button key={k} type="button" aria-pressed={k === value} onClick={() => onChange(k)} className={cx("min-h-8 shrink-0 rounded-md px-3 text-sm font-semibold whitespace-nowrap", k === value ? "bg-panel shadow-sm" : "text-soft hover:text-ink")}>{l}</button>
      ))}
    </div>
  );
}
