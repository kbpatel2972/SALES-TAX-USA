import { AlertCircle, BadgeCheck, Building2, CheckCircle2, CircleMinus, Clock, FileWarning, Gauge, Receipt, TrendingUp, UserSearch, type LucideIcon } from "lucide-react";
import { title } from "@/lib/format";
import { cx } from "./ui";

type Look = { icon: LucideIcon; tag: string };
const L = {
  none: { icon: CircleMinus, tag: "bg-sunken text-soft" },
  good: { icon: BadgeCheck, tag: "bg-good-tint text-good-ink" },
  warn: { icon: TrendingUp, tag: "bg-warn-tint text-warn-ink" },
  serious: { icon: Gauge, tag: "bg-serious-tint text-serious-ink" },
  bad: { icon: FileWarning, tag: "bg-bad-tint text-bad-ink" },
  review: { icon: UserSearch, tag: "bg-review-tint text-review-ink" },
  brand: { icon: Receipt, tag: "bg-brand-tint text-brand" },
} satisfies Record<string, Look>;

const LOOKS: Record<string, Look> = {
  "NO NEXUS IDENTIFIED": L.none,
  "APPROACHING NEXUS": L.warn,
  "ECONOMIC NEXUS THRESHOLD MET": L.serious,
  "PHYSICAL NEXUS IDENTIFIED": { ...L.serious, icon: Building2 },
  "REGISTRATION REQUIRED": L.bad,
  "REGISTRATION COMPLETED": L.good,
  "COLLECTION REQUIRED": L.brand,
  "PROFESSIONAL REVIEW REQUIRED": L.review,
  Overdue: { ...L.bad, icon: AlertCircle }, "Payment Overdue": { ...L.bad, icon: AlertCircle }, Rejected: { ...L.bad, icon: AlertCircle }, "Filed late": { ...L.serious, icon: Clock },
  Due: { ...L.warn, icon: Clock }, "Payment Required": { ...L.warn, icon: Clock }, "Due date to confirm": L.review, Upcoming: { ...L.none, icon: Clock }, Accruing: { ...L.none, icon: Clock },
  Filed: { ...L.good, icon: CheckCircle2 }, "Up to date": { ...L.good, icon: CheckCircle2 }, "No Payment Due": { ...L.good, icon: CheckCircle2 }, Active: L.good, Approved: L.good,
  "Credit Available": L.brand, "Refund Potential": L.brand, "Application In Progress": { ...L.brand, icon: Clock }, Submitted: { ...L.brand, icon: Clock }, Required: L.bad,
  YES: L.bad, REVIEW: L.review, NO: L.none,
};

export function Status({ value, label }: { value: string; label?: string }) {
  const { icon: Icon, tag } = LOOKS[value] ?? L.none;
  return (
    <span className={cx("inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[13px] font-semibold whitespace-nowrap", tag)}>
      <Icon className="size-3.5 shrink-0" aria-hidden />{label ?? (value === value.toUpperCase() ? title(value) : value)}
    </span>
  );
}
const SHORT: Record<string, string> = { "NO NEXUS IDENTIFIED": "No nexus", "APPROACHING NEXUS": "Approaching", "REGISTRATION REQUIRED": "Register", "REGISTRATION COMPLETED": "Registered", "COLLECTION REQUIRED": "Collect", "PROFESSIONAL REVIEW REQUIRED": "Review" };
export const shortStatus = (value: string) => SHORT[value];
export const statusLook = (value: string) => LOOKS[value] ?? L.none;

/** Position against a nexus threshold. The marker line is the threshold itself. */
export function ThresholdBar({ percent, outcome }: { percent: number; outcome: string }) {
  const full = 150; // the track runs to 150% so a crossed threshold is visible
  const color = outcome === "MET" ? "bg-bad" : outcome === "UNCERTAIN" ? "bg-review" : percent >= 90 ? "bg-serious" : percent >= 50 ? "bg-warn" : "bg-brand";
  return (
    <span className="flex items-center gap-2" title={`${percent}% of the threshold`}>
      <span className="relative block h-2 w-20 shrink-0 rounded-r bg-sunken" aria-hidden>
        <span className={cx("absolute inset-y-0 left-0 rounded-r", color)} style={{ width: `${Math.min(percent, full) / full * 100}%` }} />
        <span className="absolute -inset-y-1 border-l-2 border-ink" style={{ left: `${100 / full * 100}%` }} />
      </span>
      <span className="w-14 text-right text-sm">{percent > 999 ? "999%+" : `${percent}%`}</span>
    </span>
  );
}
