import { request, type FullConfig } from "@playwright/test";
import { API, ORIGIN } from "./helpers";

/**
 * Garante pré-condição dos testes: banco DEMO com ao menos uma execução concluída com oportunidades.
 * Recusa rodar contra um backend em modo real (nunca cria execuções no banco real).
 */
export default async function globalSetup(_config: FullConfig) {
  const ctx = await request.newContext();
  try {
    const health = await (await ctx.get(`${API}/health`)).json();
    if (health.mode !== "demo") throw new Error(`E2E exige backend em modo demo (atual: ${health.mode})`);
    const opps = await (await ctx.get(`${API}/opportunities?limit=1`)).json();
    if (opps.total > 0) return;
    const run = await ctx.post(`${API}/runs`, { headers: ORIGIN, data: { discover: false } });
    if (run.status() !== 202) throw new Error(`não foi possível iniciar execução demo: HTTP ${run.status()} ${await run.text()}`);
    const { id } = await run.json();
    const t0 = Date.now();
    while (Date.now() - t0 < 90_000) {
      const st = await (await ctx.get(`${API}/runs/${id}`)).json();
      if (["completed", "partial"].includes(st.status)) return;
      if (["failed", "canceled"].includes(st.status)) throw new Error(`execução demo terminou em ${st.status}`);
      await new Promise((r) => setTimeout(r, 500));
    }
    throw new Error("execução demo não terminou em 90s");
  } finally {
    await ctx.dispose();
  }
}
