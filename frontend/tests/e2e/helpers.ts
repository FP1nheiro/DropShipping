import type { APIRequestContext } from "@playwright/test";

export const API = process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8000/api/v1";
export const ORIGIN = { Origin: "http://127.0.0.1:3000" };

/** Remove itens da watchlist de um produto (deixa o teste independente do estado da demo). */
export async function clearWatchlistFor(request: APIRequestContext, productId: number) {
  const r = await request.get(`${API}/watchlist`);
  const { items } = (await r.json()) as { items: { id: number; product_id: number }[] };
  for (const it of items.filter((i) => i.product_id === productId)) {
    await request.delete(`${API}/watchlist/${it.id}`, { headers: ORIGIN });
  }
}

/** Aguarda não haver execução ativa (evita 409 entre testes). */
export async function waitNoActiveRun(request: APIRequestContext, timeoutMs = 60_000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    const r = await request.get(`${API}/dashboard`);
    const d = (await r.json()) as { active_run: unknown };
    if (!d.active_run) return;
    await new Promise((res) => setTimeout(res, 1000));
  }
  throw new Error("execução ativa não terminou");
}
