"use client";

import { useHealth } from "@/lib/health";
import { API_BASE } from "@/lib/api";

/** Banner persistente e não descartável quando o backend está em modo demo. */
export function DemoBanner() {
  const { health, error } = useHealth();
  if (error) {
    return (
      <div role="alert" className="demo-banner" style={{ background: "#3a1518", color: "#ffc9cc", borderColor: "#6b2d33" }}>
        API local indisponível ({API_BASE}): {error.message}
      </div>
    );
  }
  if (health?.mode !== "demo") return null;
  return (
    <div role="status" className="demo-banner" data-testid="demo-banner">
      MODO DEMONSTRAÇÃO — dados fictícios, não usar para decisões
    </div>
  );
}
