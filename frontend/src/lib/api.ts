"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Reference, User } from "./types";

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

export async function api<T = unknown>(path: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  const { body } = options;
  const form = body instanceof FormData;
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method: options.method ?? (body === undefined ? "GET" : "POST"),
      headers: body === undefined || form ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : form ? body : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError("The server could not be reached. Check your connection and try again.", 0);
  }
  if (res.status === 401 && !/^\/(login|setup|me$)/.test(path)) {
    window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
  }
  if (!res.ok) {
    const detail = await res.json().then((j) => j.detail).catch(() => null);
    throw new ApiError(typeof detail === "string" ? detail : "Something went wrong on the server. Try again in a moment.", res.status);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

/** Loads `path` and reloads it on demand. The previous data stays on screen while reloading. */
export function useApi<T>(path: string | null) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path: null });
  const latest = useRef(0);
  const reload = useCallback(async () => {
    if (!path) return;
    const id = ++latest.current;
    try {
      const data = await api<T>(path);
      if (id === latest.current) setState({ path, data });
    } catch (e) {
      if (id === latest.current) setState({ path, error: (e as Error).message });
    }
  }, [path]);
  useEffect(() => { void reload(); }, [reload]);
  const fresh = state.path === path;
  return { data: fresh ? state.data : undefined, error: fresh ? state.error : undefined, reload };
}

let referenceCache: Promise<Reference> | null = null;
export function useReference(): Reference | undefined {
  const [ref, setRef] = useState<Reference>();
  useEffect(() => {
    referenceCache ??= api<Reference>("/reference").catch((e) => { referenceCache = null; throw e; });
    referenceCache.then(setRef, () => {});
  }, []);
  return ref;
}

export function useMe() { return useApi<User>("/me"); }
