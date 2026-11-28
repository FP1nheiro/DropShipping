"use client";

import { useMemo, useState } from "react";
import type { ApiError, Assumption } from "@/lib/api";
import { api } from "@/lib/api";
import { toApiError } from "@/lib/useApi";
import { fmtDateTime, normalizeDecimalInput } from "@/lib/format";
import { ASSUMPTION_KEY, labelOf } from "@/lib/labels";
import { Section } from "@/components/Layout";
import { EvidenceTypeBadge } from "@/components/Badge";
import { ErrorView } from "@/components/StateViews";
import { ExternalLink } from "@/components/EvidenceLink";

export function Assumptions({ rows, onSaved }: { rows: Assumption[]; onSaved: () => void }) {
  const markets = useMemo(() => Array.from(new Set(rows.map((r) => r.market))), [rows]);
  const [market, setMarket] = useState("*");
  const visible = rows.filter((r) => market === "all" || r.market === market);
  return (
    <Section title="Custos, taxas e tributos (hipóteses)" id="assumptions">
      <p className="mb-3 text-sm muted">
        Campos percentuais (unidade <code>pct</code>) são <strong>frações</strong>: 0,049 = 4,9%; 0,20 = 20%. Valor vazio = não informado (a oportunidade fica com dado pendente).
        Itens com tipo “demo” são fictícios; ao salvar, escolha observado/estimado/hipótese.
      </p>
      <div className="mb-3 flex items-end gap-2">
        <div>
          <label htmlFor="as-market" className="label">
            Mercado
          </label>
          <select id="as-market" className="select" value={market} onChange={(e) => setMarket(e.target.value)}>
            <option value="*">* (global)</option>
            {markets
              .filter((m) => m !== "*")
              .map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            <option value="all">Todos</option>
          </select>
        </div>
      </div>
      <div className="table-wrap">
        <table className="data" data-testid="assumptions-table">
          <thead>
            <tr>
              <th scope="col">Mercado</th>
              <th scope="col">Chave</th>
              <th scope="col">Valor</th>
              <th scope="col">Moeda</th>
              <th scope="col">Tipo de evidência</th>
              <th scope="col">Fonte (URL)</th>
              <th scope="col">Notas</th>
              <th scope="col">Atualizado</th>
              <th scope="col">
                <span className="sr-only">Ações</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {visible.map((r) => (
              <Row key={`${r.market}|${r.key}`} r={r} onSaved={onSaved} />
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}

function Row({ r, onSaved }: { r: Assumption; onSaved: () => void }) {
  const [value, setValue] = useState(r.value ?? "");
  const [currency, setCurrency] = useState(r.currency ?? "");
  const [evType, setEvType] = useState(["observed", "estimated", "assumed"].includes(r.evidence_type) ? r.evidence_type : "assumed");
  const [src, setSrc] = useState(r.source_url ?? "");
  const [notes, setNotes] = useState(r.notes ?? "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const [ok, setOk] = useState(false);
  const id = `as-${r.market === "*" ? "g" : r.market}-${r.key}`;

  async function save() {
    setErr(null);
    setOk(false);
    let v: string | null = null;
    if (value.trim()) {
      v = normalizeDecimalInput(value);
      if (v === null) {
        setErr(toApiError(new Error("valor numérico inválido")));
        return;
      }
    }
    setBusy(true);
    try {
      await api.put("/settings/assumptions", {
        market: r.market,
        key: r.key,
        value: v,
        currency: currency.trim() || null,
        evidence_type: evType,
        source_url: src.trim() || null,
        notes: notes.trim() || null,
      });
      setOk(true);
      onSaved();
    } catch (e) {
      setErr(toApiError(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <tr>
        <th scope="row">{r.market}</th>
        <td>
          {labelOf(ASSUMPTION_KEY, r.key)}
          <span className="block text-xs faint">
            {r.key} · {r.unit ?? "—"}
            {r.unit === "pct" ? " (fração)" : ""}
          </span>
        </td>
        <td>
          <label htmlFor={`${id}-v`} className="sr-only">
            Valor de {r.key} ({r.market})
          </label>
          <input id={`${id}-v`} className="input w-28" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} placeholder="não informado" />
        </td>
        <td>
          <label htmlFor={`${id}-c`} className="sr-only">
            Moeda de {r.key}
          </label>
          <input id={`${id}-c`} className="input w-20 uppercase" maxLength={3} value={currency} onChange={(e) => setCurrency(e.target.value.toUpperCase())} disabled={r.unit !== "money"} />
        </td>
        <td>
          <div className="flex flex-col gap-1">
            <EvidenceTypeBadge type={r.evidence_type} />
            <label htmlFor={`${id}-t`} className="sr-only">
              Novo tipo de evidência de {r.key}
            </label>
            <select id={`${id}-t`} className="select" value={evType} onChange={(e) => setEvType(e.target.value)}>
              <option value="observed">observado</option>
              <option value="estimated">estimado</option>
              <option value="assumed">hipótese</option>
            </select>
          </div>
        </td>
        <td>
          <label htmlFor={`${id}-s`} className="sr-only">
            URL da fonte de {r.key}
          </label>
          <input id={`${id}-s`} className="input min-w-[160px]" type="url" value={src} onChange={(e) => setSrc(e.target.value)} placeholder="https://…" />
          {r.source_url && (
            <span className="text-xs">
              <ExternalLink href={r.source_url}>atual</ExternalLink>
            </span>
          )}
        </td>
        <td>
          <label htmlFor={`${id}-n`} className="sr-only">
            Notas de {r.key}
          </label>
          <input id={`${id}-n`} className="input min-w-[160px]" maxLength={500} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </td>
        <td className="whitespace-nowrap text-xs">{fmtDateTime(r.updated_at)}</td>
        <td>
          <button type="button" className="btn btn-sm" onClick={save} disabled={busy}>
            {busy ? "…" : "Salvar"}
          </button>
          {ok && (
            <span role="status" className="ml-1 text-xs text-ok">
              salvo
            </span>
          )}
        </td>
      </tr>
      {err && (
        <tr>
          <td colSpan={9}>
            <ErrorView error={err} title={`Falha ao salvar ${r.key}`} />
          </td>
        </tr>
      )}
    </>
  );
}
