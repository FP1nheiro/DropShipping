"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import type { ApiError, AppConfig } from "@/lib/api";
import { api } from "@/lib/api";
import { toApiError } from "@/lib/useApi";
import { normalizeDecimalInput } from "@/lib/format";
import { DIMENSION, labelOf } from "@/lib/labels";
import { Section, Field } from "@/components/Layout";
import { ErrorView, ActionMessage } from "@/components/StateViews";

type Kind = "dec" | "dec?" | "int" | "list" | "bool" | "text" | "kv" | "numdict";

const FIELDS: { key: string; label: string; kind: Kind; help?: string; group: string }[] = [
  { key: "budget_brl", label: "Orçamento (BRL)", kind: "dec", group: "Capital" },
  { key: "reserve_brl", label: "Reserva (BRL)", kind: "dec", group: "Capital", help: "Disponível = orçamento − reserva" },
  { key: "target_profit_brl", label: "Lucro-meta do período (BRL)", kind: "dec", group: "Capital" },
  { key: "fixed_costs_month_brl", label: "Custos fixos mensais (BRL)", kind: "dec?", group: "Capital", help: "Vazio = não informado (fica pendente)" },
  { key: "target_cost_usd", label: "Custo-alvo por unidade (USD)", kind: "dec", group: "Filtros de produto" },
  { key: "cost_ceiling_usd", label: "Teto de custo (USD)", kind: "dec", group: "Filtros de produto" },
  { key: "price_min_usd", label: "Preço mínimo (USD)", kind: "dec", group: "Filtros de produto" },
  { key: "price_max_usd", label: "Preço máximo (USD)", kind: "dec", group: "Filtros de produto" },
  { key: "margin_target", label: "Margem alvo (fração)", kind: "dec", group: "Filtros de produto", help: "0,25 = 25%" },
  { key: "delivery_target_days", label: "Prazo alvo de entrega (dias)", kind: "int", group: "Filtros de produto" },
  { key: "min_confidence", label: "Confiança mínima (0–100)", kind: "dec", group: "Filtros de produto" },
  { key: "assumed_markup", label: "Markup assumido (×)", kind: "dec", group: "Filtros de produto", help: "Usado só quando não há preço de concorrente (hipótese)" },
  { key: "countries", label: "Países (ISO-2)", kind: "list", group: "Mercados e termos", help: "Separe por vírgula ou linha" },
  { key: "search_terms", label: "Termos de busca", kind: "list", group: "Mercados e termos", help: "Um por linha" },
  { key: "restricted_keywords", label: "Palavras restritas (bloqueio)", kind: "list", group: "Mercados e termos", help: "Um por linha" },
  { key: "category_risk", label: "Risco por categoria", kind: "kv", group: "Mercados e termos", help: "Uma por linha: categoria=low|medium|high" },
  { key: "weights", label: "Pesos do score", kind: "numdict", group: "Pesos" },
  { key: "schedule_enabled", label: "Agendamento habilitado", kind: "bool", group: "Agenda e limites" },
  { key: "schedule_cron", label: "Cron (min hora dia mês dia_semana)", kind: "text", group: "Agenda e limites" },
  { key: "timezone", label: "Fuso horário", kind: "text", group: "Agenda e limites" },
  { key: "max_products_per_run", label: "Máx. produtos por execução (1–500)", kind: "int", group: "Agenda e limites" },
  { key: "max_quoted_candidates", label: "Máx. candidatos cotados (0–50)", kind: "int", group: "Agenda e limites" },
  { key: "max_markets_per_candidate", label: "Máx. mercados por candidato (1–15)", kind: "int", group: "Agenda e limites" },
  { key: "ttl", label: "Validade dos dados (horas)", kind: "numdict", group: "Agenda e limites" },
];

function toForm(cfg: AppConfig): Record<string, string | boolean | Record<string, string>> {
  const out: Record<string, string | boolean | Record<string, string>> = {};
  for (const f of FIELDS) {
    const v = cfg[f.key];
    if (f.kind === "list") out[f.key] = ((v as string[]) || []).join("\n");
    else if (f.kind === "bool") out[f.key] = !!v;
    else if (f.kind === "kv") out[f.key] = Object.entries((v as Record<string, string>) || {}).map(([k, x]) => `${k}=${x}`).join("\n");
    else if (f.kind === "numdict") out[f.key] = Object.fromEntries(Object.entries((v as Record<string, unknown>) || {}).map(([k, x]) => [k, String(x)]));
    else out[f.key] = v === null || v === undefined ? "" : String(v);
  }
  return out;
}

export function ConfigForm({ config, version, onSaved }: { config: AppConfig; version: string; onSaved: () => void }) {
  const [initial] = useState(() => toForm(config));
  const [f, setF] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const [localErr, setLocalErr] = useState<string[]>([]);
  const [ok, setOk] = useState<string | null>(null);

  function parse(): { body: Record<string, unknown>; errors: string[] } {
    const body: Record<string, unknown> = {};
    const errors: string[] = [];
    for (const fd of FIELDS) {
      const cur = f[fd.key];
      if (JSON.stringify(cur) === JSON.stringify(initial[fd.key])) continue;
      switch (fd.kind) {
        case "dec":
        case "dec?": {
          const s = String(cur).trim();
          if (!s && fd.kind === "dec?") body[fd.key] = null;
          else {
            const n = normalizeDecimalInput(s);
            if (n === null) errors.push(`${fd.label}: número inválido`);
            else body[fd.key] = n;
          }
          break;
        }
        case "int": {
          const s = String(cur).trim();
          if (!/^\d+$/.test(s)) errors.push(`${fd.label}: inteiro inválido`);
          else body[fd.key] = Number(s);
          break;
        }
        case "list":
          body[fd.key] = String(cur)
            .split(/[\n,]/)
            .map((x) => x.trim())
            .filter(Boolean);
          break;
        case "bool":
        case "text":
          body[fd.key] = cur;
          break;
        case "kv": {
          const d: Record<string, string> = {};
          for (const line of String(cur).split("\n")) {
            if (!line.trim()) continue;
            const i = line.lastIndexOf("=");
            if (i <= 0) {
              errors.push(`${fd.label}: linha sem "=": ${line}`);
              continue;
            }
            d[line.slice(0, i).trim()] = line.slice(i + 1).trim();
          }
          body[fd.key] = d;
          break;
        }
        case "numdict": {
          const d: Record<string, string | number> = {};
          for (const [k, v] of Object.entries(cur as Record<string, string>)) {
            const n = normalizeDecimalInput(v);
            if (n === null) errors.push(`${fd.label} / ${k}: número inválido`);
            else d[k] = fd.key === "ttl" ? Number(n) : n;
          }
          body[fd.key] = d;
          break;
        }
      }
    }
    return { body, errors };
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    setOk(null);
    const { body, errors } = parse();
    setLocalErr(errors);
    if (errors.length) return;
    if (Object.keys(body).length === 0) {
      setOk("Nenhuma alteração para salvar.");
      return;
    }
    setBusy(true);
    try {
      const r = await api.put<{ config_version: string }>("/settings", body);
      setOk(`Configuração salva (${Object.keys(body).join(", ")}). Nova versão: ${r.config_version}.`);
      onSaved();
    } catch (e2) {
      setErr(toApiError(e2));
    } finally {
      setBusy(false);
    }
  }

  const groups = Array.from(new Set(FIELDS.map((x) => x.group)));
  return (
    <Section title="Configuração do negócio" id="config">
      <p className="mb-3 text-sm muted">Versão atual: {version}. Apenas campos alterados são enviados (PUT /settings).</p>
      <form onSubmit={submit} aria-label="Configuração do negócio" noValidate>
        {groups.map((g) => (
          <fieldset key={g} className="mb-4 rounded-md border border-line p-3">
            <legend className="px-1 text-sm font-semibold">{g}</legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {FIELDS.filter((x) => x.group === g).map((fd) => {
                const id = `cfg-${fd.key}`;
                const v = f[fd.key];
                if (fd.kind === "bool")
                  return (
                    <label key={fd.key} className="inline-flex items-center gap-2 self-end text-sm">
                      <input type="checkbox" checked={!!v} onChange={(e) => setF({ ...f, [fd.key]: e.target.checked })} />
                      {fd.label}
                    </label>
                  );
                if (fd.kind === "numdict") {
                  const d = v as Record<string, string>;
                  return (
                    <fieldset key={fd.key} className="sm:col-span-2 lg:col-span-4">
                      <legend className="label">{fd.label}</legend>
                      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
                        {Object.entries(d).map(([k, x]) => (
                          <Field key={k} id={`${id}-${k}`} label={fd.key === "weights" ? labelOf(DIMENSION, k) : k}>
                            <input
                              id={`${id}-${k}`}
                              className="input"
                              inputMode="decimal"
                              value={x}
                              onChange={(e) => setF({ ...f, [fd.key]: { ...d, [k]: e.target.value } })}
                            />
                          </Field>
                        ))}
                      </div>
                    </fieldset>
                  );
                }
                const multi = fd.kind === "list" || fd.kind === "kv";
                return (
                  <div key={fd.key} className={multi ? "sm:col-span-1 lg:col-span-2" : undefined}>
                    <Field id={id} label={fd.label} help={fd.help}>
                      {multi ? (
                        <textarea id={id} className="textarea" rows={5} value={String(v)} onChange={(e) => setF({ ...f, [fd.key]: e.target.value })} aria-describedby={fd.help ? `${id}-help` : undefined} />
                      ) : (
                        <input
                          id={id}
                          className="input"
                          inputMode={fd.kind === "text" ? undefined : "decimal"}
                          value={String(v)}
                          onChange={(e) => setF({ ...f, [fd.key]: e.target.value })}
                          aria-describedby={fd.help ? `${id}-help` : undefined}
                        />
                      )}
                    </Field>
                  </div>
                );
              })}
            </div>
          </fieldset>
        ))}
        <div className="flex gap-2">
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Salvando…" : "Salvar alterações"}
          </button>
          <button type="button" className="btn" onClick={() => { setF(initial); setErr(null); setLocalErr([]); setOk(null); }}>
            Descartar alterações
          </button>
        </div>
        <div className="mt-3 space-y-2" aria-live="polite">
          {localErr.length > 0 && (
            <ActionMessage kind="error">
              <ul className="list-disc pl-5">
                {localErr.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
            </ActionMessage>
          )}
          {err && <ErrorView error={err} title="Configuração rejeitada" />}
          {ok && <ActionMessage kind="ok">{ok}</ActionMessage>}
        </div>
      </form>
    </Section>
  );
}
