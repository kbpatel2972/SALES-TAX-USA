"use client";
import { SendHorizontal } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Button, ConfidenceTag, Notice, Official, Page, cx } from "@/components/ui";
import { api } from "@/lib/api";
import type { Confidence } from "@/lib/types";

interface Answer { kind: string; lines: string[]; needs: string[]; mode: "library" | "claude"; disclaimer: string; sources: { label: string; source: string | null; url: string | null; confidence: Confidence; version: number }[] }
interface Turn { question: string; answer?: Answer; error?: string }

const SAMPLES = ["Which states require registration?", "Do I have nexus in California?", "When is my next return due?", "How much sales tax is outstanding?", "Is SaaS taxable in Texas?", "Do marketplace sales count toward the threshold?", "Which states changed their thresholds?", "Do I need to file a zero return in Ohio?"];
const TONE: Record<string, string> = { "Confirmed legal requirement": "bg-bad-tint text-bad-ink", "Potential obligation": "bg-serious-tint text-serious-ink", "Suggested action": "bg-warn-tint text-warn-ink", "Professional review required": "bg-review-tint text-review-ink", Information: "bg-brand-tint text-brand" };

const linked = (text: string) => text.split(/(https?:\/\/[^\s)]+)/).map((part, i) => (i % 2 ? <a key={i} className="link break-all" href={part} target="_blank" rel="noreferrer">{part}</a> : part));

export default function Assistant() {
  const { id } = useParams<{ id: string }>();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (turns.length) end.current?.scrollIntoView({ block: "end" }); }, [turns]);
  const ask = async (question: string) => {
    if (busy || question.trim().length < 2) return;
    setText(""); setBusy(true);
    setTurns((t) => [...t, { question }]);
    const finish = (extra: Partial<Turn>) => setTurns((t) => [...t.slice(0, -1), { ...t[t.length - 1], ...extra }]);
    try { finish({ answer: await api<Answer>(`/companies/${id}/assistant`, { body: { question } }) }); } catch (e) { finish({ error: (e as Error).message }); } finally { setBusy(false); }
  };
  return (
    <Page title="Assistant" lead="Answers come only from the rule library and this company's records. When they don't hold the answer, it says so.">
      <div className="max-w-3xl">
        {!turns.length && <div className="mb-5 flex flex-wrap gap-2">{SAMPLES.map((s) => <Button small key={s} onClick={() => ask(s)}>{s}</Button>)}</div>}
        <div className="space-y-6" aria-live="polite">
          {turns.map((t, i) => (
            <article key={i}>
              <h2 className="mb-2 font-semibold">{t.question}</h2>
              {t.error ? <Notice tone="bad">{t.error}</Notice> : !t.answer ? <p className="text-soft">Checking the rules and records…</p> : (
                <div className="rounded-lg border border-line bg-panel p-4">
                  <span className={cx("inline-block rounded px-2 py-0.5 text-sm font-semibold", TONE[t.answer.kind] ?? "bg-sunken")}>{t.answer.kind}</span>
                  <div className="mt-2 space-y-1.5">{t.answer.lines.map((l, n) => <p key={n}>{linked(l)}</p>)}</div>
                  {t.answer.needs.length > 0 && <Notice tone="warn" className="mt-3"><p className="font-semibold">Needed for a better answer</p><ul>{t.answer.needs.map((n) => <li key={n}>{n}</li>)}</ul></Notice>}
                  {t.answer.sources.length > 0 && <details className="mt-3 text-sm"><summary className="font-semibold">Sources ({t.answer.sources.length})</summary><ul className="mt-2 space-y-1.5">{t.answer.sources.map((s) => <li key={s.label + s.url} className="flex flex-wrap items-center gap-x-2">{s.label}: <Official href={s.url}>{s.source ?? "Source"}</Official> <ConfidenceTag level={s.confidence} /></li>)}</ul></details>}
                  <p className="mt-3 border-t border-line pt-2 text-sm text-soft">{t.answer.mode === "claude" ? "Written by Claude from the rule library and this company's records. " : ""}{t.answer.disclaimer}</p>
                </div>)}
            </article>))}
        </div>
        <form className="sticky bottom-0 mt-5 flex gap-2 bg-page py-4" onSubmit={(e) => { e.preventDefault(); void ask(text); }}>
          <input aria-label="Your question" className="field" placeholder="Ask about nexus, registration, taxability, due dates or payments" value={text} maxLength={2000} onChange={(e) => setText(e.target.value)} />
          <Button type="submit" kind="primary" busy={busy}><SendHorizontal className="size-4" aria-hidden />Ask</Button>
        </form>
        <div ref={end} />
      </div>
    </Page>
  );
}
