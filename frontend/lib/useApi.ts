"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "./api";

export interface ApiState<T> {
  data: T | null;
  error: ApiError | null;
  /** true somente durante o primeiro fetch (sem dados ainda) ou após mudança de path */
  loading: boolean;
  /** true durante qualquer fetch (inclui refresh silencioso) */
  fetching: boolean;
  reload: () => Promise<void>;
}

/** GET simples com cancelamento. path=null desativa. */
export function useApi<T>(path: string | null): ApiState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [fetching, setFetching] = useState<boolean>(!!path);
  const [loadedPath, setLoadedPath] = useState<string | null>(null);
  const ctrl = useRef<AbortController | null>(null);

  const run = useCallback(async () => {
    if (!path) return;
    ctrl.current?.abort();
    const c = new AbortController();
    ctrl.current = c;
    setFetching(true);
    try {
      const d = await api.get<T>(path, c.signal);
      if (c.signal.aborted) return;
      setData(d);
      setError(null);
      setLoadedPath(path);
    } catch (e) {
      if (c.signal.aborted || (e as { name?: string })?.name === "AbortError") return;
      setError(e instanceof ApiError ? e : new ApiError(0, "unknown", String(e)));
      setLoadedPath(path);
    } finally {
      if (!c.signal.aborted) setFetching(false);
    }
  }, [path]);

  useEffect(() => {
    void run();
    return () => ctrl.current?.abort();
  }, [run]);

  return { data, error, loading: !!path && loadedPath !== path, fetching, reload: run };
}

export function toApiError(e: unknown): ApiError {
  return e instanceof ApiError ? e : new ApiError(0, "unknown", e instanceof Error ? e.message : String(e));
}
