"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { ApiError, OpportunityDetail, ProductDetail, ScenarioCalcResponse, SettingsResponse } from "@/lib/api";
import { api } from "@/lib/api";
import { useApi, toApiError } from "@/lib/useApi";
import { fmtDate, fmtMoney, fmtNumber, normalizeDecimalInput } from "@/lib/format";
import { Section, Field, Stat } from "@/components/Layout";
import { ErrorView, Loading } from "@/components/StateViews";
import { Int } from "@/components/Money";
import { ScenarioValues } from "./OpportunityPanel";

type Form = Record<string, string>;

const FIELDS: { key: string; label: string; help?: string; currencyKey?: string; required?: boolean }[] = [
  { key: "price", label: "Preço final ao cliente", currencyKey: "price_cur", required: true },
  { key: "product_cost", label: "Custo do produto", currencyKey: "product_cur", required: true },
  { key: "shipping", label: "Frete", currencyKey: "shipping_cur", required: true },
  { key: "tax", label: "Tributo cobrado do cliente (fração)", help: "0,20 = 20% (IVA/GST embutido no preço)", required: true },
  { key: "gateway_pct", label: "Taxa % do gateway (fração)", help: "0,049 = 4,9% (informe 0 se não houver)", required: true },
  { key: "gateway_fixed", label: "Taxa fixa do gateway", currencyKey: "gateway_fixed_cur", help: "Informe 0 se não houver", required: true },
  { key: "platform_pct", label: "Taxa % da plataforma (fração)" },
  { key: "fx_spread_pct", label: "Spread de câmbio (fração)" },
  { key: "loss_pct", label: "Provisão devoluções/perdas (fração)" },
  { key: "cac", label: "CAC por pedido (opcional)", currencyKey: "cac_cur", help: "Se vazio, usa CPC ÷ conversão" },
  { key: "cpc", label: "CPC (opcional)", currencyKey: "cpc_cur" },
  { key: "conversion", label: "Taxa de conversão (fração)", help: "0,02 = 2% dos cliques" },
  { key: "margin_target", label: "Margem alvo (fração)", required: true },
  { key: "fixed_costs", label: "Custos fixos do período (BRL)" },
  { key: "target_profit", label: "Lucro-meta do período (BRL)" },
  { key: "fx_rate", label: "Câmbio manual (BRL por 1 unidade)", currencyKey: "fx_cur", help: "Opcional: sobrepõe a taxa do banco (hipótese)" },
];

function round2(x: string | null | undefined): string {
  if (x === null || x === undefined || x === "") return "";
  const n = Number(x);
  return Number.isFinite(n) ? n.toFixed(2) : "";
}

function prefill(opp: OpportunityDetail, p: ProductDetail, s: SettingsResponse): Form {
  const a = (market: string, key: string) => s.assumptions.find((x) => x.market === market && x.key === key);
  const val = (market: string, key: string) => a(market, key)?.value ?? "";
  const listing = p.listings.find((l) => l.id === opp.listing_id);
  const logEv = opp.breakdown?.dimensions?.logistics?.evidence_ids || [];
  const quotes = p.shipping_quotes.filter((q) => q.listing_id === opp.listing_id && q.dest_country === opp.market);
  const quote = quotes.find((q) => q.evidence_id !== null && logEv.includes(q.evidence_id)) || quotes[0];
  const cfg = s.config as Record<string, unknown>;
  return {
    price: round2(opp.suggested_price),
    price_cur: opp.price_currency || "USD",
    product_cost: listing?.price ?? "",
    product_cur: listing?.currency || "USD",
    shipping: quote?.cost ?? "",
    shipping_cur: quote?.currency || "USD",
    tax: val(opp.market, "collected_tax_rate"),
    gateway_pct: val("*", "gateway_fee_pct"),
    gateway_fixed: val("*", "gateway_fee_fixed"),
    gateway_fixed_cur: a("*", "gateway_fee_fixed")?.currency || "USD",
    platform_pct: val("*", "platform_fee_pct"),
    fx_spread_pct: val("*", "fx_spread_pct"),
    loss_pct: val("*", "loss_provision_pct"),
    cac: val("*", "cac_usd"),
    cac_cur: "USD",
    cpc: val("*", "cpc_usd"),
    cpc_cur: "USD",
    conversion: val("*", "conversion_rate"),
    margin_target: String(cfg.margin_target ?? "0.25"),
    fixed_costs: cfg.fixed_costs_month_brl == null ? "" : String(cfg.fixed_costs_month_brl),
    target_profit: String(cfg.target_profit_brl ?? ""),
    fx_rate: "",
    fx_cur: opp.price_currency && opp.price_currency !== "BRL" ? opp.price_currency : "USD",
  };
}

export function Simulator({ opp, product }: { opp: OpportunityDetail; product: ProductDetail }) {
  const settings = useApi<SettingsResponse>("/settings");
  return (
    <Section title="Simulador de cenário" id="simulator">
      <p className="mb-3 text-sm muted">
        Simulação determinística (POST /scenarios/calculate) pré-preenchida com os valores desta oportunidade e das hipóteses configuradas. Altere livremente; nada é salvo.
      </p>
      {settings.loading ? (
        <Loading lines={4} />
      ) : settings.error ? (
        <ErrorView error={settings.error} onRetry={settings.reload} title="Não foi possível carregar hipóteses" />
      ) : settings.data ? (
        <SimForm key={opp.id} initial={prefill(opp, product, settings.data)} />
      ) : null}
    </Section>
  );
}

function SimForm({ initial }: { initial: Form }) {
  const [f, setF] = useState<Form>(initial);
  const [invalid, setInvalid] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const [res, setRes] = useState<ScenarioCalcResponse | null>(null);
  const set = (k: string, v: string) => setF((p) => ({ ...p, [k]: v }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    const bad: string[] = [];
    const dec = (k: string, required = false): string | null => {
      const raw = f[k] ?? "";
      if (!raw.trim()) {
        if (required) bad.push(k);
        return null;
      }
      const n = normalizeDecimalInput(raw);
      if (n === null) bad.push(k);
      return n;
    };
    const money = (k: string, ck: string, required = false) => {
      const v = dec(k, required);
      return v === null ? null : { amount: v, currency: (f[ck] || "USD").toUpperCase() };
    };
    const body: Record<string, unknown> = {
      price_final: money("price", "price_cur", true),
      product_cost: money("product_cost", "product_cur", true),
      shipping_cost: money("shipping", "shipping_cur", true),
      collected_tax_rate: dec("tax", true),
      margin_target: dec("margin_target", true),
      // gateway sempre explícito (0 é válido): vazio nunca vira "gateway grátis" em silêncio
      gateway_pct: dec("gateway_pct", true),
      gateway_fixed: money("gateway_fixed", "gateway_fixed_cur", true),
    };
    const opt: [string, string][] = [
      ["platform_pct", "platform_pct"],
      ["fx_spread_pct", "fx_spread_pct"],
      ["loss_provision_pct", "loss_pct"],
      ["conversion_rate", "conversion"],
      ["fixed_costs_period_brl", "fixed_costs"],
      ["target_profit_brl", "target_profit"],
    ];
    for (const [api_k, k] of opt) {
      const v = dec(k);
      if (v !== null) body[api_k] = v;
    }
    const cac = money("cac", "cac_cur");
    if (cac) body.cac = cac;
    const cpc = money("cpc", "cpc_cur");
    if (cpc) body.cpc = cpc;
    const fx = dec("fx_rate");
    if (fx) body.fx_overrides = { [(f.fx_cur || "USD").toUpperCase()]: fx };
    setInvalid(bad);
    if (bad.length) return;
    setBusy(true);
    setErr(null);
    try {
      setRes(await api.post<ScenarioCalcResponse>("/scenarios/calculate", body));
    } catch (e2) {
      setErr(toApiError(e2));
      setRes(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <form onSubmit={submit} aria-label="Simulador" noValidate>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {FIELDS.map((fd) => (
            <Field key={fd.key} id={`sim-${fd.key}`} label={fd.label + (fd.required ? " *" : "")} help={fd.help} error={invalid.includes(fd.key) ? (fd.required && !f[fd.key]?.trim() ? "obrigatório" : "número inválido") : null}>
              <div className="flex gap-1">
                <input
                  id={`sim-${fd.key}`}
                  className="input"
                  inputMode="decimal"
                  value={f[fd.key] ?? ""}
                  aria-invalid={invalid.includes(fd.key) || undefined}
                  aria-describedby={fd.help ? `sim-${fd.key}-help` : undefined}
                  onChange={(e) => set(fd.key, e.target.value)}
                />
                {fd.currencyKey && (
                  <input
                    aria-label={`Moeda de ${fd.label}`}
                    className="input w-[72px] uppercase"
                    maxLength={3}
                    value={f[fd.currencyKey] ?? ""}
                    onChange={(e) => set(fd.currencyKey!, e.target.value.toUpperCase())}
                  />
                )}
              </div>
            </Field>
          ))}
        </div>
        <div className="mt-3 flex gap-2">
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Calculando…" : "Calcular cenário"}
          </button>
          <button type="button" className="btn" onClick={() => { setF(initial); setRes(null); setErr(null); setInvalid([]); }}>
            Restaurar valores da oportunidade
          </button>
        </div>
      </form>
      <div className="mt-4" aria-live="polite">
        {err && <ErrorView error={err} title="Cálculo rejeitado" />}
        {res && (
          <div data-testid="simulator-result" className="space-y-3">
            <p className="text-sm muted">{res.note}</p>
            <dl className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <Stat label="Capacidade (pedidos simultâneos)" value={<Int value={res.capacity_orders ?? null} />} />
              <Stat label="Custo antecipado por pedido" value={res.upfront_per_order_brl ? fmtMoney(res.upfront_per_order_brl, "BRL") : "—"} />
              <Stat label="Moeda de cálculo" value={res.scenario.calc_currency} />
            </dl>
            <div className="grid gap-3 md:grid-cols-2">
              <div className="table-wrap">
                <h3 className="border-b border-line px-3 py-2 text-sm font-semibold">Com aquisição paga (CAC informado)</h3>
                <ScenarioValues s={res.scenario} testId="sim-scenario" />
              </div>
              <div className="table-wrap">
                <h3 className="border-b border-line px-3 py-2 text-sm font-semibold">Orgânico (CAC = 0)</h3>
                <ScenarioValues s={res.organic} />
              </div>
            </div>
            <details className="text-sm">
              <summary className="cursor-pointer">Câmbio utilizado</summary>
              <ul className="mt-2 space-y-1">
                {Object.entries(res.fx_used).map(([pair, v]) => (
                  <li key={pair} className="tabular">
                    {pair}: {fmtNumber(v.rate, 6)} · {v.date ? fmtDate(v.date) : "sem data"} · {v.source}
                  </li>
                ))}
              </ul>
            </details>
          </div>
        )}
      </div>
    </>
  );
}
