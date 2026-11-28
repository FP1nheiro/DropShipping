"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ApiError, Paged, Run, SettingsResponse } from "@/lib/api";
import { api, buildQuery, reportUrl } from "@/lib/api";
import { useApi, toApiError } from "@/lib/useApi";
import { fmtDateTime } from "@/lib/format";
import { RUN_ACTIVE } from "@/lib/labels";
import { PageHeader, Section, Field } from "@/components/Layout";
import { Loading, ErrorView, Empty, ActionMessage } from "@/components/StateViews";
import { RunStatusBadge } from "@/components/Badge";
import { Pagination, TableWrap } from "@/components/Table";

export default function RunsPage() {
  return (
    <Suspense fallback={<Loading lines={8} />}>
      <Inner />
    </Suspense>
  );
}

function Inner() {
  const sp = useSearchParams();
  const router = useRouter();
  const page = Math.max(1, Number(sp.get("page") || "1") || 1);
  const { data, error, loading, reload } = useApi<Paged<Run>>(`/runs${buildQuery({ page, page_size: 20 })}`);
  const anyActive = !!data?.items.some((r) => RUN_ACTIVE.has(r.status));

  useEffect(() => {
    if (!anyActive) return;
    const t = setInterval(() => void reload(), 3000);
    return () => clearInterval(t);
  }, [anyActive, reload]);

  return (
    <>
      <PageHeader title="Runs & Reports" subtitle="Execuções de pesquisa, progresso, quotas e relatórios." />
      <div className="grid gap-4">
        <StartRun onStarted={(id) => router.push(`/runs/${id}`)} />
        <Section title="Execuções" id="runs">
          {loading ? (
            <Loading lines={6} />
          ) : error ? (
            <ErrorView error={error} onRetry={reload} />
          ) : !data || data.total === 0 ? (
            <Empty>Nenhuma execução registrada.</Empty>
          ) : (
            <>
              <TableWrap>
                <table className="data" data-testid="runs-table">
                  <thead>
                    <tr>
                      <th scope="col">Execução</th>
                      <th scope="col">Estado</th>
                      <th scope="col">Origem</th>
                      <th scope="col">Etapa</th>
                      <th scope="col">Criada</th>
                      <th scope="col">Finalizada</th>
                      <th scope="col" className="num">Pendências</th>
                      <th scope="col">Relatórios</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((r) => (
                      <tr key={r.id}>
                        <th scope="row">
                          <Link href={`/runs/${r.id}`}>#{r.id}</Link>
                        </th>
                        <td>
                          <RunStatusBadge status={r.status} />
                        </td>
                        <td>{r.trigger}</td>
                        <td>{r.current_stage ?? "—"}</td>
                        <td className="whitespace-nowrap">{fmtDateTime(r.created_at)}</td>
                        <td className="whitespace-nowrap">{fmtDateTime(r.finished_at)}</td>
                        <td className="num">{r.pending_tasks_count}</td>
                        <td className="whitespace-nowrap">
                          <a href={reportUrl(r.id, "markdown")} download>
                            Markdown
                          </a>{" "}
                          ·{" "}
                          <a href={reportUrl(r.id, "csv")} download>
                            CSV
                          </a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
              <Pagination page={data.page} pageSize={data.page_size} total={data.total} onPage={(p) => router.replace(`/runs${buildQuery({ page: p })}`)} />
            </>
          )}
        </Section>
      </div>
    </>
  );
}

function StartRun({ onStarted }: { onStarted: (id: number) => void }) {
  const settings = useApi<SettingsResponse>("/settings");
  const cfg = settings.data?.config;
  const [countries, setCountries] = useState<string[] | null>(null);
  const [maxProducts, setMaxProducts] = useState("");
  const [maxQuoted, setMaxQuoted] = useState("");
  const [discover, setDiscover] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);

  useEffect(() => {
    if (cfg && countries === null) {
      setCountries(cfg.countries);
      setMaxProducts(String(cfg.max_products_per_run));
      setMaxQuoted(String(cfg.max_quoted_candidates));
    }
  }, [cfg, countries]);

  const selected = new Set(countries || []);
  function toggle(c: string) {
    const n = new Set(selected);
    if (n.has(c)) n.delete(c);
    else n.add(c);
    setCountries((cfg?.countries || []).filter((x) => n.has(x)));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    if (!countries || countries.length === 0) {
      setErr(toApiError(new Error("Selecione ao menos um país.")));
      return;
    }
    setBusy(true);
    try {
      const body: Record<string, unknown> = { countries, discover };
      if (maxProducts.trim()) body.max_products = Number(maxProducts);
      if (maxQuoted.trim()) body.max_quoted = Number(maxQuoted);
      const run = await api.post<Run>("/runs", body);
      onStarted(run.id);
    } catch (e2) {
      setErr(toApiError(e2));
    } finally {
      setBusy(false);
    }
  }

  const conflictId = err?.status === 409 && err.details && typeof err.details === "object" ? (err.details as { run_id?: number }).run_id : undefined;

  return (
    <Section title="Nova pesquisa" id="start-run">
      {settings.loading ? (
        <Loading lines={3} />
      ) : settings.error ? (
        <ErrorView error={settings.error} onRetry={settings.reload} />
      ) : (
        <form onSubmit={submit} aria-label="Iniciar pesquisa">
          <fieldset>
            <legend className="label">Países (da configuração)</legend>
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {(cfg?.countries || []).map((c) => (
                <label key={c} className="inline-flex items-center gap-1 text-sm">
                  <input type="checkbox" checked={selected.has(c)} onChange={() => toggle(c)} name="countries" value={c} />
                  {c}
                </label>
              ))}
            </div>
            <div className="mt-1 flex gap-2">
              <button type="button" className="btn btn-sm" onClick={() => setCountries(cfg?.countries || [])}>
                Todos
              </button>
              <button type="button" className="btn btn-sm" onClick={() => setCountries([])}>
                Nenhum
              </button>
            </div>
          </fieldset>
          <div className="mt-3 grid gap-3 sm:grid-cols-3 sm:items-end">
            <Field id="run-max-products" label="Máx. produtos (1–500)">
              <input id="run-max-products" className="input" type="number" min={1} max={500} value={maxProducts} onChange={(e) => setMaxProducts(e.target.value)} />
            </Field>
            <Field id="run-max-quoted" label="Máx. candidatos cotados (0–50)" help="Cada cotação CJ consome pontos da quota">
              <input id="run-max-quoted" className="input" type="number" min={0} max={50} value={maxQuoted} onChange={(e) => setMaxQuoted(e.target.value)} aria-describedby="run-max-quoted-help" />
            </Field>
            <label className="inline-flex items-center gap-2 text-sm">
              <input type="checkbox" checked={discover} onChange={(e) => setDiscover(e.target.checked)} />
              Descobrir novos produtos nos conectores (discover)
            </label>
          </div>
          <div className="mt-3">
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? "Iniciando…" : "Iniciar pesquisa"}
            </button>
          </div>
          {err && (
            <div className="mt-3">
              {err.status === 409 ? (
                <ActionMessage kind="error">
                  {err.message}. {conflictId && <Link href={`/runs/${conflictId}`}>Acompanhar #{conflictId}</Link>}
                </ActionMessage>
              ) : (
                <ErrorView error={err} title="Não foi possível iniciar" />
              )}
            </div>
          )}
        </form>
      )}
    </Section>
  );
}
