"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { ApiError, OpportunityDetail, ProductDetail, ScenarioResult } from "@/lib/api";
import { api } from "@/lib/api";
import { toApiError } from "@/lib/useApi";
import { fmtDateTime, fmtMoney, fmtNumber, fmtPercent, fmtInt, DASH } from "@/lib/format";
import { DECISION, DIMENSION, ESSENTIAL, FINANCE_FLAG, FINANCE_VALUE, SCENARIO, SCENARIO_ORDER, labelOf } from "@/lib/labels";
import { Section, Stat, Field } from "@/components/Layout";
import { Badge, BoolBadge, EvidenceTypeBadge, PriceBasisBadge, StatusBadge } from "@/components/Badge";
import { Money, Percent, Score, Int } from "@/components/Money";
import { EvidenceLinks, ExternalLink } from "@/components/EvidenceLink";
import { Empty, ErrorView, ActionMessage } from "@/components/StateViews";
import { Meter } from "@/components/Charts";
import { Simulator } from "./Simulator";

export function OpportunityPanel({ opp, product, onReviewed }: { opp: OpportunityDetail; product: ProductDetail; onReviewed: () => void }) {
  const dims = Object.entries(opp.breakdown?.dimensions || {});
  return (
    <>
      <Section title={`Oportunidade #${opp.id} — ${opp.market}`} id="opportunity">
        <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
          <StatusBadge status={opp.status} />
          <span className="muted">avaliada em {fmtDateTime(opp.created_at)} · config {opp.config_version ?? DASH}</span>
        </div>
        {opp.status_reasons?.length > 0 && (
          <ul className="mb-3 list-disc pl-5 text-sm">
            {opp.status_reasons.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
        )}
        <dl className="grid grid-cols-2 gap-2 md:grid-cols-4">
          <Stat label="Score ajustado" value={<Score value={opp.score_adjusted} />} />
          <Stat label="Score observado" value={<Score value={opp.score_observed} />} />
          <Stat label="Confiança" value={<Score value={opp.confidence} />} />
          <Stat label="Cobertura" value={<Percent value={opp.coverage} digits={0} />} />
          <Stat
            label="Preço sugerido"
            value={<Money value={opp.suggested_price} currency={opp.price_currency} />}
            hint={<PriceBasisBadge basis={opp.price_basis} />}
          />
          <Stat label="Custo total" value={<Money value={opp.landed_cost_usd} currency="USD" />} hint="produto + frete" />
          <Stat label="Contribuição pré-ads" value={<Money value={opp.contribution_pre_ads} currency="USD" />} hint={<Percent value={opp.margin_pre_ads} />} />
          <Stat label="Caixa antecipado/pedido" value={<Money value={opp.cash_upfront_brl} currency="BRL" />} hint={`prazo máx. ${opp.delivery_days_max ?? DASH} dias`} />
        </dl>
        {opp.supplier && (
          <p className="mt-3 text-sm muted">
            Fornecedor: {opp.supplier.name} ({opp.supplier.provider}) · origem {opp.supplier.origin_country ?? DASH} · SKU {opp.variant_sku ?? DASH} ·{" "}
            <ExternalLink href={opp.supplier.url}>página do fornecedor</ExternalLink>
          </p>
        )}
      </Section>

      <Section title="Pontuação por dimensão" id="score-breakdown">
        {dims.length === 0 ? (
          <Empty>Sem detalhamento de pontuação.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="data" data-testid="score-breakdown">
              <caption>
                Versão {opp.breakdown?.version ?? DASH}. Score ajustado = observado × confiança/cobertura. Qualidade, atualidade e comparabilidade em 0–100.
              </caption>
              <thead>
                <tr>
                  <th scope="col">Dimensão</th>
                  <th scope="col" className="num">Score</th>
                  <th scope="col" className="num">Peso</th>
                  <th scope="col" className="num">Qualidade</th>
                  <th scope="col" className="num">Atualidade</th>
                  <th scope="col" className="num">Comparabilidade</th>
                  <th scope="col">Explicação</th>
                  <th scope="col">Evidências</th>
                </tr>
              </thead>
              <tbody>
                {dims.map(([k, d]) => (
                  <tr key={k}>
                    <th scope="row">{labelOf(DIMENSION, k)}</th>
                    <td className="num">
                      <Meter value={d.score === null ? null : Number(d.score)} label={`score ${k}`} />
                    </td>
                    <td className="num">{fmtNumber(d.weight)}</td>
                    <td className="num">{fmtNumber(d.quality, 0)}</td>
                    <td className="num">{fmtNumber(d.freshness, 0)}</td>
                    <td className="num">{fmtNumber(d.comparability, 0)}</td>
                    <td className="min-w-[260px]">{d.explanation ?? DASH}</td>
                    <td>
                      <EvidenceLinks ids={d.evidence_ids} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Dados pendentes" id="missing">
          {opp.missing && opp.missing.length > 0 ? (
            <ul className="list-disc pl-5 text-sm" data-testid="missing-list">
              {opp.missing.map((m, i) => (
                <li key={i}>{m}</li>
              ))}
            </ul>
          ) : (
            <Empty>Nenhum dado pendente registrado.</Empty>
          )}
          {opp.finance?.essentials && (
            <>
              <h3 className="mt-4 mb-2 text-sm font-semibold">Evidências essenciais</h3>
              <ul className="flex flex-wrap gap-2">
                {Object.entries(opp.finance.essentials).map(([k, v]) => (
                  <li key={k}>
                    <Badge tone={v === "ok" ? "ok" : v === "missing" ? "bad" : "warn"}>
                      {labelOf(ESSENTIAL, k)}: {v === "ok" ? "ok" : v === "missing" ? "ausente" : v}
                    </Badge>
                  </li>
                ))}
              </ul>
            </>
          )}
        </Section>
        <Section title="Checklist regulatório" id="regulatory">
          {opp.regulatory_checklist.length === 0 ? (
            <Empty>Sem itens regulatórios cadastrados para {opp.market}.</Empty>
          ) : (
            <ul className="space-y-2 text-sm">
              {opp.regulatory_checklist.map((c, i) => (
                <li key={i} className="flex flex-wrap items-start gap-2">
                  <BoolBadge value={!!c.verified} yes="verificado" no="não verificado" />
                  <span>{c.item}</span>
                  {c.source && <ExternalLink href={c.source}>fonte</ExternalLink>}
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-xs faint">Checklist informativo; a verificação é responsabilidade do operador.</p>
        </Section>
      </div>

      <FinanceSection opp={opp} />

      <Simulator opp={opp} product={product} />

      <Section title="Evidências da oportunidade" id="evidence">
        {opp.evidence.length === 0 ? (
          <Empty>Sem evidências vinculadas.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th scope="col">ID</th>
                  <th scope="col">Provedor</th>
                  <th scope="col">Tipo</th>
                  <th scope="col">Geo</th>
                  <th scope="col">Coletado</th>
                  <th scope="col">Expira</th>
                  <th scope="col">Fonte</th>
                </tr>
              </thead>
              <tbody>
                {opp.evidence.map((e) => (
                  <tr key={e.id}>
                    <th scope="row" className="tabular">
                      #{e.id}
                    </th>
                    <td>{e.provider}</td>
                    <td>
                      <EvidenceTypeBadge type={e.evidence_type} />
                    </td>
                    <td>{e.geo ?? DASH}</td>
                    <td className="whitespace-nowrap">{fmtDateTime(e.collected_at)}</td>
                    <td className="whitespace-nowrap">{fmtDateTime(e.expires_at)}</td>
                    <td className="break-all">
                      <ExternalLink href={e.source_url} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <ReviewSection opp={opp} onReviewed={onReviewed} />
    </>
  );
}

export function ScenarioValues({ s, testId }: { s: ScenarioResult; testId?: string }) {
  const cur = s.calc_currency;
  return (
    <>
      <table className="data" data-testid={testId}>
        <thead>
          <tr>
            <th scope="col">Métrica</th>
            <th scope="col" className="num">
              Valor
            </th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(s.values).map(([k, v]) => {
            const meta = FINANCE_VALUE[k];
            let txt: string;
            if (v === null || v === undefined) txt = DASH;
            else if (!meta) txt = fmtNumber(v);
            else if (meta.kind === "money") txt = fmtMoney(v, cur);
            else if (meta.kind === "brl") txt = fmtMoney(v, "BRL");
            else if (meta.kind === "pct") txt = fmtPercent(v);
            else if (meta.kind === "int") txt = fmtInt(v);
            else txt = `${fmtNumber(v)}×`;
            return (
              <tr key={k}>
                <th scope="row" title={k}>
                  {meta?.label ?? k}
                </th>
                <td className="num">
                  {txt}
                  {(v === null || v === undefined) && <span className="sr-only"> sem dados</span>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {(s.flags.length > 0 || s.missing.length > 0) && (
        <div className="space-y-1 px-3 py-2 text-xs">
          {s.flags.map((f) => (
            <p key={f}>
              <Badge tone="warn">alerta</Badge> {FINANCE_FLAG[f] ?? f}
            </p>
          ))}
          {s.missing.map((m) => (
            <p key={m}>
              <Badge tone="bad">faltando</Badge> {m}
            </p>
          ))}
        </div>
      )}
    </>
  );
}

function FinanceSection({ opp }: { opp: OpportunityDetail }) {
  const f = opp.finance;
  const scen = f?.scenarios || {};
  const keys = [...SCENARIO_ORDER.filter((k) => k in scen), ...Object.keys(scen).filter((k) => !SCENARIO_ORDER.includes(k) && !k.endsWith("_note"))];
  const notes = Object.entries(scen).filter(([k, v]) => k.endsWith("_note") && typeof v === "string") as [string, string][];
  return (
    <Section title="Cenários financeiros (por pedido)" id="finance">
      {!f ? (
        <Empty>Sem cálculo financeiro para esta oportunidade.</Empty>
      ) : (
        <>
          <dl className="mb-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
            <Stat label="Capital disponível" value={<Money value={f.available_capital_brl} currency="BRL" />} />
            <Stat label="Capacidade (pedidos simultâneos)" value={<Int value={f.capacity_orders} />} />
            <Stat label="Dados" value={f.demo ? "demo (fictícios)" : "base real"} />
          </dl>
          {f.capacity_alert && <ActionMessage kind="info">{f.capacity_alert}</ActionMessage>}
          {notes.map(([k, v]) => (
            <p key={k} className="mt-2 text-sm">
              <Badge tone="warn">observação</Badge> {v}
            </p>
          ))}
          <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3" data-testid="finance-scenarios">
            {keys.map((k) => {
              const s = scen[k];
              return (
                <div key={k} className="table-wrap">
                  <h3 className="border-b border-line px-3 py-2 text-sm font-semibold">
                    {labelOf(SCENARIO, k)} {s && typeof s === "object" ? <span className="text-xs faint">({s.calc_currency})</span> : null}
                  </h3>
                  {s && typeof s === "object" ? (
                    <ScenarioValues s={s} />
                  ) : (
                    <p className="px-3 py-3 text-sm faint">sem dados (hipóteses ausentes)</p>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
    </Section>
  );
}

function ReviewSection({ opp, onReviewed }: { opp: OpportunityDetail; onReviewed: () => void }) {
  const [decision, setDecision] = useState("needs_more_evidence");
  const [note, setNote] = useState("");
  const [author, setAuthor] = useState("operador");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok?: string; err?: ApiError } | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const r = await api.post<{ id: number; status: string }>(`/opportunities/${opp.id}/review`, {
        decision,
        note: note.trim() || null,
        author: author.trim() || "operador",
      });
      setMsg({ ok: `Decisão registrada. Estado atual: ${r.status}.` });
      setNote("");
      onReviewed();
    } catch (err) {
      setMsg({ err: toApiError(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section title="Revisão humana" id="review">
      <p className="mb-3 text-sm muted">
        A aprovação apenas marca a oportunidade como “Aprovado p/ teste”; não dispara compra, pedido ou anúncio. Só é possível aprovar itens “Pronto p/ revisão”.
      </p>
      <form onSubmit={submit} className="grid gap-3 md:grid-cols-[220px_1fr_200px_auto] md:items-end" aria-label="Registrar revisão">
        <Field id="rv-decision" label="Decisão">
          <select id="rv-decision" className="select" value={decision} onChange={(e) => setDecision(e.target.value)}>
            {Object.entries(DECISION).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </Field>
        <Field id="rv-note" label="Anotação">
          <input id="rv-note" className="input" value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
        </Field>
        <Field id="rv-author" label="Autor">
          <input id="rv-author" className="input" value={author} maxLength={80} required onChange={(e) => setAuthor(e.target.value)} />
        </Field>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? "Registrando…" : "Registrar decisão"}
        </button>
      </form>
      <div className="mt-3">
        {msg?.ok && <ActionMessage kind="ok">{msg.ok}</ActionMessage>}
        {msg?.err &&
          (msg.err.status === 409 ? (
            <ActionMessage kind="error">Não permitido: {msg.err.message}</ActionMessage>
          ) : (
            <ErrorView error={msg.err} title="Falha ao registrar" />
          ))}
      </div>
      <h3 className="mt-4 mb-2 text-sm font-semibold">Histórico de revisões</h3>
      {opp.reviews.length === 0 ? (
        <Empty>Nenhuma revisão registrada.</Empty>
      ) : (
        <ul className="space-y-1 text-sm">
          {opp.reviews.map((r) => (
            <li key={r.id}>
              <span className="tabular muted">{fmtDateTime(r.created_at)}</span> · <strong>{labelOf(DECISION, r.decision)}</strong> por {r.author}
              {r.note ? ` — ${r.note}` : ""}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
