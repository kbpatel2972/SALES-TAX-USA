/** Reads the sample clients' screens from a running preview of the app. Only GETs, calculations and assistant questions are sent; nothing is changed.
    node record.mjs http://localhost:3000 EMAIL PASSWORD > data.json */
import { readFileSync } from "node:fs";
const [base, email, password] = process.argv.slice(2);
const login = await fetch(`${base}/api/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }) });
if (!login.ok) throw new Error(`Sign-in failed: ${login.status}`);
const Cookie = login.headers.getSetCookie().map((c) => c.split(";")[0]).join("; ");
const call = async (path, body) => {
  const r = await fetch(`${base}/api${path}`, { method: body ? "POST" : "GET", headers: { Cookie, ...(body && { "Content-Type": "application/json" }) }, body: body && JSON.stringify(body) });
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r;
};
const out = { date: new Date().toISOString().slice(0, 10), get: {}, files: {}, rates: {}, answers: {} };
const get = async (path, keep = (x) => x) => (out.get[path] = keep(await (await call(path)).json()));
const file = async (path) => {
  const r = await call(path);
  out.files[path] = { name: /filename="?([^";]+)/.exec(r.headers.get("content-disposition") ?? "")?.[1] ?? "sample", type: r.headers.get("content-type"), data: Buffer.from(await r.arrayBuffer()).toString("base64") };
};

const isSample = (c) => c.legal_name.endsWith("(sample)");
const companies = await get("/companies", (l) => l.filter(isSample));
await get("/companies?archived=false", (l) => l.filter(isSample));
await get("/companies?archived=true", (l) => l.filter(isSample));
const ids = companies.map((c) => c.id);
const me = await get("/me");
await get("/users", (l) => l.filter((u) => u.id === me.id));
await get("/audit", (l) => l.filter((a) => a.company_id == null ? a.action.startsWith("user.setup") : ids.includes(a.company_id)));
const reference = await get("/reference");
await get("/rules/coverage");
for (const c of ["ECONOMIC_NEXUS", "PHYSICAL_NEXUS", "STATE_RATE", "SOURCING", "TAXABILITY", "FILING", "PENALTY", "AUTHORITY"]) { await get(`/rules?category=${c}`); await get(`/rules?category=${c}&history=true`); }

const samples = JSON.parse(readFileSync(new URL("./samples.json", import.meta.url)));
const rate = async (ship_from) => {
  for (const s of samples) {
    const ship_to = { state: s.to.state, zip: s.to.zip ?? null, city: s.to.city ?? null, county: s.to.county ?? null };
    out.rates[[ship_from.state, ship_from.zip ?? "", s.label].join("|")] = await (await call("/rates/calculate", { ship_from, ship_to, category: s.category, amount: 100, date: out.date })).json();
  }
};
await rate({ state: "OR", zip: null, city: null, county: null });

const QUESTIONS = ["Which states require registration?", "Do I have nexus in California?", "When is my next return due?", "How much sales tax is outstanding?", "Is SaaS taxable in Texas?", "Do marketplace sales count toward the threshold?", "Which states changed their thresholds?", "Do I need to file a zero return in Ohio?"];
for (const f of ["/import-template/summary", "/import-template/transactions"]) await file(f);
for (const id of ids) {
  const p = `/companies/${id}`;
  const company = await get(p);
  for (const x of ["analysis", "sales", "imports", "calendar", "registrations", "documents", "alerts", "snapshots", "activity"]) await get(`${p}/${x}`);
  for (const s of out.get[`${p}/snapshots`]) await get(`${p}/snapshots/${s.id}`);
  for (const s of Object.keys(reference.states)) await get(`${p}/analysis/${s}`);
  for (const k of ["management", "nexus", "registration", "calendar", "liability"]) {
    await get(`${p}/reports/${k}`);
    for (const f of ["pdf", "xlsx"]) await file(`${p}/reports/${k}?format=${f}`);
  }
  for (const l of company.locations) await rate({ state: l.state, zip: l.zip, city: l.city });
  for (const q of QUESTIONS) out.answers[`${id}|${q}`] = await (await call(`${p}/assistant`, { question: q })).json();
}
process.stdout.write(JSON.stringify(out));
