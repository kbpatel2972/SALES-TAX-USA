"use client";
import { Activity, Bell, BookOpen, Building2, CalendarDays, Calculator, FileText, History, LayoutGrid, LogOut, Map, Menu, MessageSquareText, Percent, Receipt, Settings, Table2, Users, Wallet, X, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useParams, usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api, useApi, useMe } from "@/lib/api";
import type { Company, User } from "@/lib/types";
import { Loading, Notice, cx } from "./ui";

const Me = createContext<User | null>(null);
export const useUser = () => useContext(Me)!;
/** Client accounts can look but not change anything. */
export const useCanEdit = () => useUser().role !== "client";

type Item = [path: string, label: string, icon: LucideIcon];
const COMPANY: Item[] = [
  ["", "Dashboard", Map], ["/sales", "Sales data", Table2], ["/registrations", "Registrations", FileText], ["/returns", "Returns", CalendarDays], ["/payments", "Payments", Wallet], ["/alerts", "Alerts", Bell],
  ["/rates", "Rate calculator", Calculator], ["/assistant", "Assistant", MessageSquareText], ["/reports", "Reports", Receipt], ["/history", "History", History], ["/profile", "Company profile", Settings],
];

export function Shell({ children }: { children: ReactNode }) {
  const me = useMe();
  const router = useRouter();
  const path = usePathname();
  const { id } = useParams<{ id?: string }>();
  const [open, setOpen] = useState(false);
  const company = useApi<Company>(me.data && id ? `/companies/${id}` : null);
  useEffect(() => { setOpen(false); }, [path]);
  useEffect(() => { if (me.error) router.replace(`/login?next=${encodeURIComponent(path)}`); }, [me.error, path, router]);
  if (!me.data) return <Loading />;
  const user = me.data;

  const firm: Item[] = [["/", "Clients", Building2], ["/rules", "Rule library", BookOpen], ["/taxability", "Taxability", LayoutGrid], ["/rates", "Rate calculator", Percent]];
  if (user.role === "admin") firm.push(["/users", "Users", Users], ["/activity", "Activity log", Activity]);
  const base = id ? `/clients/${id}` : "";
  const items = id ? COMPANY.map(([p, l, i]) => [base + p, l, i] as Item) : firm;
  const active = (href: string) => (href === "/" ? path === "/" || path === "/clients/new" : href === base ? path === base || path.startsWith(`${base}/states`) : path === href);

  const links = (list: Item[]) => list.map(([href, label, Icon]) => (
    <li key={href}>
      <Link href={href} aria-current={active(href) ? "page" : undefined} className={cx("flex min-h-10 items-center gap-2.5 rounded-md px-3 text-[15px]", active(href) ? "bg-white/15 font-semibold text-white" : "text-white/75 hover:bg-white/10 hover:text-white")}>
        <Icon className="size-4.5 shrink-0" aria-hidden />{label}
      </Link>
    </li>
  ));

  return (
    <Me value={user}>
      <div className="min-h-dvh lg:grid lg:grid-cols-[232px_minmax(0,1fr)]">
        <aside className="bg-rail text-white lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:overflow-y-auto">
          <div className="flex items-center justify-between px-4 py-3 lg:pt-5">
            <Link href="/" className="font-bold leading-tight">Sales tax compliance</Link>
            <button type="button" className="grid size-10 place-items-center rounded-md hover:bg-white/10 lg:hidden" aria-expanded={open} aria-controls="nav" aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen(!open)}>{open ? <X aria-hidden /> : <Menu aria-hidden />}</button>
          </div>
          <nav id="nav" aria-label="Main" className={cx("flex-1 flex-col gap-4 px-2 pb-4 lg:flex", open ? "flex" : "hidden")}>
            {id && (
              <div className="mx-1 rounded-md bg-black/20 px-3 py-2">
                <p className="font-semibold leading-snug break-words">{company.data?.legal_name ?? " "}</p>
                <Link href="/" className="text-sm text-white/75 underline underline-offset-3 hover:text-white">All clients</Link>
              </div>
            )}
            <ul className="space-y-0.5">{links(items)}</ul>
            {id && <div><p className="px-3 pb-1 text-sm text-white/60">Firm</p><ul className="space-y-0.5">{links(firm.slice(1, 3))}</ul></div>}
            <div className="mt-auto border-t border-white/15 px-3 pt-3 text-sm">
              <Link href="/account" className="block truncate font-semibold hover:underline">{user.name}</Link>
              <p className="text-white/70">{{ admin: "Administrator", staff: "Staff", client: "Client, read only" }[user.role]}</p>
              <button type="button" className="mt-1 inline-flex min-h-8 items-center gap-1.5 text-white/75 hover:text-white" onClick={async () => { await api("/logout", { method: "POST" }); window.location.assign("/login"); }}><LogOut className="size-4" aria-hidden />Sign out</button>
            </div>
          </nav>
        </aside>
        <main className="min-w-0">
          {company.error ? <div className="p-8"><Notice tone="bad">{company.error} <Link href="/" className="underline">Go to clients</Link></Notice></div> : children}
        </main>
      </div>
    </Me>
  );
}
