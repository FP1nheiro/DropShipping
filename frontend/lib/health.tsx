"use client";

import { createContext, useContext } from "react";
import type { ReactNode } from "react";
import type { Health } from "./api";
import { useApi } from "./useApi";
import type { ApiError } from "./api";

interface HealthCtx {
  health: Health | null;
  error: ApiError | null;
  loading: boolean;
}

const Ctx = createContext<HealthCtx>({ health: null, error: null, loading: true });

export function HealthProvider({ children }: { children: ReactNode }) {
  const { data, error, loading } = useApi<Health>("/health");
  return <Ctx.Provider value={{ health: data, error, loading }}>{children}</Ctx.Provider>;
}

export function useHealth(): HealthCtx {
  return useContext(Ctx);
}
