export type Confidence = "VERIFIED" | "SECONDARY" | "UNVERIFIED";
export type Id = number;

export interface User { id: Id; email: string; name: string; role: "admin" | "staff" | "client"; active: boolean; company_ids?: Id[] }

export interface Reference {
  states: Record<string, string>; no_tax: string[]; categories: Record<string, string>; presence_kinds: Record<string, string>; entity_types: string[];
  frequencies: string[]; registration_statuses: string[]; rule_categories: string[]; periods: Record<string, string>;
}

export interface RuleRef {
  id: Id; version: number; confidence: Confidence; source_name: string | null; source_url: string | null; effective_from: string; effective_to: string | null;
  verified_on: string | null; signed_off_by: string | null; notes: string | null;
}

export interface Economic {
  applicable: boolean; outcome: "MET" | "NOT_MET" | "UNCERTAIN" | "NOT_APPLICABLE"; percent: number; relevant_sales: number; relevant_sales_low?: number; transactions: number;
  threshold: number | null; threshold_op?: "gt" | "gte"; txn_threshold?: number | null; join?: "AND" | "OR" | null; excess?: number; period?: string; window?: string;
  basis?: string; marketplace?: "INCLUDE" | "EXCLUDE"; goods_only?: boolean; exclusions?: string[]; established_on: string | null; collection_start: string | null; register_by?: string | null;
  start_confirmed?: boolean; trailing: boolean; sensitive_to: string[]; upcoming: { percent: number; window: string; outcome: string; nexus_on: string; start: string } | null; steps: string[]; rule: RuleRef | null;
}

export interface PhysicalItem {
  kind: string; label: string; start_date: string | null; end_date: string | null; days_per_year: number | null; details: string | null; result: string; ended: boolean;
  implication: string; info_needed: string[]; rule: RuleRef | null;
}

export interface StateResult {
  state: string; name: string; has_tax: boolean; economic: Economic; physical: { outcome: "ESTABLISHED" | "REVIEW" | "NONE"; since: string | null; items: PhysicalItem[] };
  totals: Record<"gross" | "taxable" | "marketplace" | "direct" | "resale" | "all_gross", number>; registration_required: "YES" | "NO" | "REVIEW"; registration_reasons: string[]; review_points: string[];
  certainty: string; authority: string | null; authority_links: Record<"website" | "register_url" | "file_url" | "pay_url", string | null>; register_by: string | null; collect_from: string | null;
  registration_status: string; stage: string; permit_number: string | null; registered: boolean; collection: "COLLECT" | "REGISTER_FIRST" | "WAIT_FOR_PERMIT" | "REVIEW" | "NO"; collection_text: string;
  filing_required: "YES" | "AFTER_REGISTRATION" | "REVIEW" | "NO"; filing_frequency: string | null; exposure: boolean; approaching: boolean; alert_percent: number; badges: string[]; status: string; actions: string[];
  returns_status?: string | null; next_due?: string | null; payment_status?: string | null; amount_due?: number;
}

export interface Summary {
  analyzed: number; economic: number; physical: number; registration_required: number; registered: number; collection: number; filing: number; approaching: number; review: number; exposure: number; total_sales: number;
}
export interface Deadline { state: string; name: string; period_start: string; period_end: string; due: string; status: string }
export interface Analysis {
  as_of: string; company: { id: Id; legal_name: string }; warnings: string[]; states: StateResult[]; disclaimer: string;
  summary: Summary & { returns_due: number; overdue: number; payments_due: number; amount_due: number; next_deadlines: Deadline[] };
}

export interface Presence { id: Id; state: string; kind: string; start_date: string | null; end_date: string | null; days_per_year: number | null; details: string | null }
export interface Location { id: Id; label: string; kind: string; address: string | null; city: string | null; state: string; zip: string | null }
export interface Company {
  id: Id; legal_name: string; dba: string | null; entity_type: string; ein: string | null; formation_state: string | null; formation_date: string | null; address: string | null; city: string | null; state: string;
  zip: string | null; start_date: string | null; year_end: string | null; nature: string | null; categories: string[]; website: string | null; contact_name: string | null; contact_email: string | null;
  contact_phone: string | null; alert_levels: number[]; archived: boolean; presences: Presence[]; locations: Location[];
}

export interface Sales {
  id: Id; state: string; period_type: "month" | "quarter" | "year"; period_start: string; period_end: string; gross_sales: number; taxable_sales: number; exempt_sales: number; wholesale_sales: number; resale_sales: number;
  nontaxable_sales: number; transactions: number; marketplace_sales: number; direct_sales: number; other_sales: number; returns: number; marketplace_taxable: number | null; marketplace_transactions: number | null;
  service_digital_sales: number | null; tax_collected: number | null; marketplace_tax_collected: number | null; tax_liability: number | null; category: string | null; source: string;
}
export interface Batch { id: Id; filename: string; kind: string; rows_ok: number; rows_error: number; issues: number; errors: { row: number; level: string; message: string }[]; created_at: string }

export interface Registration {
  id: Id; state: string; status: string; application_date: string | null; reference: string | null; approval_date: string | null; permit_number: string | null; effective_date: string | null; collection_started: string | null;
  cancelled_date: string | null; filing_frequency: string | null; first_return_due: string | null; average_local_rate: number | null; checklist: Record<string, boolean>; notes: string | null;
}
export interface Doc { id: Id; state: string | null; filename: string; size: number; uploaded_by: string; created_at: string }

export interface Period {
  state: string; name: string; period_start: string; period_end: string; frequency: string; due: string | null; payment_due: string | null; statutory_due: string | null; status: string; filed_on: string | null; confirmation: string | null;
  liability: number | null; liability_basis: string; rate_used: number | null; tax_collected: number | null; credits: number; paid: number; paid_on: string | null; entered_collected: number | null; notes: string | null; net_due: number | null; difference: number | null; payment_status: string;
  figures: { gross: number; taxable: number; direct_taxable: number; exempt: number; marketplace: number; returns: number; marketplace_tax: number; notes: string[] }; zero_return: string; rule: RuleRef | null; rate_confidence: Confidence | null;
}
export interface Calendar { as_of: string; rows: Period[]; missing: { state: string; name: string; reason: string }[] }

export interface Alert { key: string; level: "critical" | "serious" | "warning" | "info"; kind: string; state: string; title: string; detail: string; date: string | null; acknowledged_by: string | null }

export interface Rule extends RuleRef {
  state: string; category: string; key: string; value: Record<string, unknown>; source_date: string | null; signed_off_at: string | null; superseded_by: Id | null; created_by: string; created_at: string;
  next?: { effective_from: string; value: Record<string, unknown>; notes: string | null } | null;
}
export interface Audit { id: Id; at: string; user_email: string; company_id: Id | null; action: string; detail: Record<string, unknown> }
