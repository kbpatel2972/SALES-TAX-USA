/** The app's own screens, run from one file with recorded answers in place of the server. */
import { useEffect, useState, type ComponentType } from "react";
import { createRoot } from "react-dom/client";
import Account from "@/app/(app)/account/page";
import Activity from "@/app/(app)/activity/page";
import Clients from "@/app/(app)/page";
import NewClient from "@/app/(app)/clients/new/page";
import Dashboard from "@/app/(app)/clients/[id]/page";
import Alerts from "@/app/(app)/clients/[id]/alerts/page";
import Assistant from "@/app/(app)/clients/[id]/assistant/page";
import History from "@/app/(app)/clients/[id]/history/page";
import Payments from "@/app/(app)/clients/[id]/payments/page";
import Profile from "@/app/(app)/clients/[id]/profile/page";
import CompanyRates from "@/app/(app)/clients/[id]/rates/page";
import Registrations from "@/app/(app)/clients/[id]/registrations/page";
import Reports from "@/app/(app)/clients/[id]/reports/page";
import Returns from "@/app/(app)/clients/[id]/returns/page";
import SalesData from "@/app/(app)/clients/[id]/sales/page";
import State from "@/app/(app)/clients/[id]/states/[state]/page";
import Rates from "@/app/(app)/rates/page";
import Rules from "@/app/(app)/rules/page";
import Taxability from "@/app/(app)/taxability/page";
import Users from "@/app/(app)/users/page";
import { Shell } from "@/components/shell";
import { Button, Panel } from "@/components/ui";
import { day } from "@/lib/format";
import Link from "next/link";
import { usePlace } from "next/navigation";
import SAMPLES from "./samples.json";

interface Recording {
  date: string;
  get: Record<string, unknown>;
  files: Record<string, { name: string; type: string; data: string }>;
  rates: Record<string, unknown>;
  answers: Record<string, unknown>;
}
type Rule = { state: string };

const bytes = (b64: string) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
let tape: Recording;
let toast: (text: string) => void = () => {};

const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const refuse = (detail: string, notify = false) => { if (notify) toast(detail); return reply({ detail }, 409); };
const plain = (s: unknown) => String(s ?? "").trim().toLowerCase();

function answer(path: string, method: string, body: any): Response {
  if (method === "GET") {
    if (path in tape.get) return reply(tape.get[path]);
    const [base, query] = path.split("?");
    const q = new URLSearchParams(query);
    const state = q.get("state");
    if (state) {
      q.delete("state");
      const all = tape.get[q.size ? `${base}?${q}` : base] as Rule[] | undefined;
      if (all) return reply(all.filter((r) => r.state === state));
    }
    if (q.has("as_of")) return refuse(`This review file holds the position on ${day(tape.date)} only. The installed app works out any date.`);
    return refuse("This is not part of the review file.");
  }
  if (path === "/rates/calculate") {
    const { ship_from: from, ship_to: to } = body;
    const s = SAMPLES.find((x) => (["state", "city", "zip", "county"] as const).every((k) => plain((x.to as Record<string, string>)[k]) === plain(to[k])) && x.category === body.category);
    const found = s && Number(body.amount) === 100 && body.date === tape.date && tape.rates[[from.state, from.zip ?? "", s.label].join("|")];
    return found ? reply(found) : refuse("This review file holds the sample sales listed at the top only. The installed app works out any address.");
  }
  const company = /^\/companies\/(\d+)\/assistant$/.exec(path)?.[1];
  if (company) {
    const key = Object.keys(tape.answers).find((k) => plain(k) === plain(`${company}|${body.question}`));
    return key ? reply(tape.answers[key]) : refuse("This review file holds answers to the sample questions only. Open Assistant from the menu again to see them.");
  }
  return refuse("Nothing is saved in this review file. This works in the installed app.", true);
}

window.fetch = async (input, init) => answer(String(input).replace(/^\/api/, ""), init?.method ?? "GET", typeof init?.body === "string" ? JSON.parse(init.body) : null);

document.addEventListener("click", (e) => {
  const link = (e.target as Element).closest?.('a[href^="/api/"]');
  if (!link) return;
  e.preventDefault();
  const f = tape.files[link.getAttribute("href")!.slice(4)];
  if (!f) return toast("This file is not part of the review file. The installed app makes it.");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes(f.data)], { type: f.type }));
  a.download = f.name;
  a.click();
});

const PAGES: [RegExp, ComponentType][] = [
  [/^\/$/, Clients], [/^\/clients\/new$/, NewClient], [/^\/clients\/\d+$/, Dashboard], [/^\/clients\/\d+\/states\/\w+$/, State],
  ...Object.entries({ sales: SalesData, registrations: Registrations, returns: Returns, payments: Payments, alerts: Alerts, rates: CompanyRates, assistant: Assistant, reports: Reports, history: History, profile: Profile }).map(([k, C]) => [new RegExp(`^/clients/\\d+/${k}$`), C] as [RegExp, ComponentType]),
  [/^\/rules$/, Rules], [/^\/taxability$/, Taxability], [/^\/rates$/, Rates], [/^\/users$/, Users], [/^\/activity$/, Activity], [/^\/account$/, Account],
];

const TOUR: [string, string, string][] = [
  ["/clients/1", "Dashboard", "The map, the deadlines and every state's status. Tap a state to open it."],
  ["/clients/1/states/CA", "California", "Economic and physical nexus, the registration, and the rules behind each result."],
  ["/clients/1/registrations", "Registrations", "Where to register, with the details each state asks for."],
  ["/clients/1/returns", "Returns", "Which returns are due and which are late."],
  ["/clients/1/payments", "Payments", "Tax worked out, collected, paid and still owed."],
  ["/clients/1/rates", "Rate calculator", "Nine sample sales, with exact, uncertain and missing rates."],
  ["/clients/1/reports", "Reports", "Five reports, with PDF and Excel copies."],
  ["/rules", "Rule library", "The rules, their sources and how far each is confirmed."],
];

function Tour() {
  return (
    <div className="px-4 pt-5 sm:px-8">
      <Panel title="Start your review here" note="These are the app's real screens with invented clients. You can tap through everything, but nothing is saved.">
        <ol className="grid gap-x-8 gap-y-2.5 sm:grid-cols-2">{TOUR.map(([href, name, what], i) => <li key={href} className="flex gap-2.5"><span className="w-4 shrink-0 text-soft tabular-nums">{i + 1}.</span><span><Link href={href} className="link font-semibold">{name}</Link><span className="block text-sm text-soft">{what}</span></span></li>)}</ol>
        <p className="mt-4 border-t border-line pt-3 text-sm">Look for the labels beside each rule. <b>Confirmed</b> was checked against an official source. <b>Secondary source</b> comes from another published source and still needs an official check. <b>UNVERIFIED</b> must be checked before anyone relies on it. No rule has been signed off by a tax professional yet.</p>
      </Panel>
    </div>
  );
}

function SampleSales() {
  const run = (s: (typeof SAMPLES)[number]) => {
    const form = document.querySelector<HTMLFormElement>("#page form")!;
    const set = (name: string, value: string) => { const f = form.elements.namedItem(name) as HTMLInputElement | null; if (f) f.value = value; };
    const to = s.to as Record<string, string>;
    set("from_state", "OR");
    for (const k of ["from_city", "from_county", "from_zip"]) set(k, "");
    for (const k of ["state", "city", "county", "zip"]) set(k, to[k] ?? "");
    set("category", s.category); set("amount", "100"); set("date", tape.date);
    form.requestSubmit();
    if (innerWidth < 1024) setTimeout(() => document.querySelector("#page form")!.closest(".grid")?.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "center" }), 150);
  };
  return (
    <div className="px-4 pt-5 sm:px-8">
      <Panel title="Sample sales to try" note="$100 each. The result appears below the form."><div className="flex flex-wrap gap-2">{SAMPLES.map((s) => <Button small key={s.label} onClick={() => run(s)}>{s.label}</Button>)}</div></Panel>
    </div>
  );
}

function App() {
  const { url, visit } = usePlace();
  const path = url.split("?")[0];
  const [message, setMessage] = useState("");
  useEffect(() => { toast = setMessage; }, []);
  useEffect(() => { if (!message) return; const t = setTimeout(() => setMessage(""), 5000); return () => clearTimeout(t); }, [message]);
  const Screen = PAGES.find(([p]) => p.test(path))?.[1] ?? Clients;
  return (
    <>
      <p id="sample" className="sticky top-0 z-20 bg-warn px-3 py-1.5 text-center text-sm font-semibold text-[#2b1d00]">Review copy with sample data. The clients and their figures are invented.</p>
      <Shell><div key={visit} id="page">{path === "/" && <Tour />}{/\/rates$/.test(path) && <SampleSales />}<Screen /></div></Shell>
      {message && <p role="status" popover="manual" ref={(n) => n?.showPopover()} className="fixed inset-x-0 top-auto bottom-4 mx-auto w-fit max-w-[calc(100vw-24px)] rounded-lg bg-ink px-4 py-3 text-page shadow-2xl">{message}</p>}
    </>
  );
}

const packed = document.getElementById("data")!.textContent!.trim();
new Response(new Blob([bytes(packed)]).stream().pipeThrough(new DecompressionStream("gzip"))).json().then((data: Recording) => {
  tape = data;
  createRoot(document.getElementById("root")!).render(<App />);
}).catch(() => { document.getElementById("root")!.textContent = "This viewer cannot open the file. Open it in Chrome, Edge or Safari, kept up to date."; });
