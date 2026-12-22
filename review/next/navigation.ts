/** Stands in for next/navigation. The place is kept in memory, so it works from a file on a phone, and in the address where the browser allows it. */
import { useSyncExternalStore } from "react";

let at = { url: location.hash.startsWith("#/") ? location.hash.slice(1) : "/", visit: 0 };
const listeners = new Set<() => void>();
const show = (url: string) => { at = { url, visit: at.visit + 1 }; listeners.forEach((f) => f()); window.scrollTo(0, 0); };

export function go(url: string) {
  try { history.pushState(null, "", `#${url}`); } catch { /* some viewers do not allow it */ }
  show(url);
}
window.addEventListener("popstate", () => show(location.hash.startsWith("#/") ? location.hash.slice(1) : "/"));

const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };
export const usePlace = () => useSyncExternalStore(subscribe, () => at);
export const usePathname = () => usePlace().url.split("?")[0];
export const useSearchParams = () => new URLSearchParams(usePlace().url.split("?")[1] ?? "");
export function useParams<T>(): T {
  const [, id, state] = /^\/clients\/(\d+)(?:\/states\/(\w+))?/.exec(usePathname()) ?? [];
  return { id, state } as T;
}
const router = { push: go, replace: go };
export const useRouter = () => router;
