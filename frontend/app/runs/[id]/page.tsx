"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import type { ApiError, Run, RunDetail } from "@/lib/api";
import { api, reportUrl } from "@/lib/api";
import { useApi, toApiError } from "@/lib/useApi";
import { fmtDateTime, fmtNumber } from "@/lib/format";
import { COUNTER_LABEL, PROVIDER_NAME, RUN_ACTIVE, labelOf } from "@/lib/labels";
import { PageHeader, Section, Stat } from "@/components/Layout";
import { Loading, ErrorView, Empty, ActionMessage } from "@/components/StateViews";
import { Badge, RunStatusBadge } from "@/components/Badge";
import { Int } from "@/components/Money";

function show(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "number") return fmtNumber(v);
  if (typeof v === "string" || typeof v === "boolean") return String(v);
  return JSON.stringify(v);
}

export default function RunDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const { data, error, loading, reload, fetching } = useApi<RunDetail>(id ? `/runs/${encodeURIComponent(id)}` : null);
  const active = !!data && RUN_ACTIVE.has(data.status);
  const [cancelErr, setCancelErr] = useState<ApiError | null>(null);
  const [cancelMsg, setCancelMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => void reload(), 3000);
    return () => clearInterval(t);
  }, [active, reload]);

  async function cancel() {
    setBusy(true);
    setCancelErr(null);
    setCancelMsg(null);
    try {
      const r = await api.post<Run>(`/runs/${id}/cancel`, {});
      setCancelMsg(r.status === "canceled" ? "Execução cancelada." : "Cancelamento solicitado; a execução para na próxima etapa segura.");
      void reload();
    } catch (e) {
      setCancelErr(toApiError(e));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Loading lines={10} />;
  if (error) return <ErrorView error={error} onRetry={reload} />;
  if (!data) return null;
  const r = data;

  return (
    <>
      <p className="mb-2 text-sm">
        <Link href="/runs">← Runs & Reports</Link>
      </p>
      <PageHeader
        title={`Execução #${r.id}`}
        subtitle={
          <span className="inline-flex flex-wrap items-center gap-2">
            <span data-testid="run-status">
              <RunStatusBadge status={r.status} />
            </span>
            <span>
              {r.kind} · origem {r.trigger} · config {r.config_version ?? "—"}
            </span>
            {active && <span className="text-xs faint" aria-live="polite">{fetching ? "atualizando…" : "atualização automática a cada 3 s"}</span>}
          </span>
        }
        actions={
          <>
            {active && (
              <button type="button" className="btn btn-danger" onClick={cancel} disabled={busy || r.cancel_requested}>
                {r.cancel_requested ? "Cancelamento solicitado" : busy ? "Cancelando…" : "Cancelar execução"}
              </button>
            )}
            <a className="btn" href={reportUrl(r.id, "markdown")} download>
              Relatório Markdown
            </a>
            <a className="btn" href={reportUrl(r.id, "csv")} download>
              Relatório CSV
            </a>
          </>
        }
      />
      {cancelMsg && (
        <div className="mb-3">
          <ActionMessage kind="ok">{cancelMsg}</ActionMessage>
        </div>
      )}
      {cancelErr && (
        <div className="mb-3">
          <ErrorView error={cancelErr} title="Não foi possível cancelar" />
        </div>
      )}
      {r.error && (
        <div className="mb-3">
          <ActionMessage kind="error">Erro da execução: {r.error}</ActionMessage>
        </div>
      )}

      <div className="grid gap-4">
        <Section title="Progresso" id="progress">
          <dl className="grid grid-cols-2 gap-2 md:grid-cols-4">
            <Stat label="Etapa atual" value={r.current_stage ?? "—"} />
            <Stat label="Criada" value={<span className="text-sm">{fmtDateTime(r.created_at)}</span>} />
            <Stat label="Iniciada" value={<span className="text-sm">{fmtDateTime(r.started_at)}</span>} />
            <Stat label="Finalizada" value={<span className="text-sm">{fmtDateTime(r.finished_at)}</span>} />
          </dl>
          {r.progress && Object.keys(r.progress).length > 0 && (
            <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
              {Object.entries(r.progress).map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="muted">{k}</dt>
                  <dd className="tabular break-all">{show(v)}</dd>
                </div>
              ))}
            </dl>
          )}
        </Section>

        <Section title="Contadores" id="counters">
          {!r.counters || Object.keys(r.counters).length === 0 ? (
            <Empty>Sem contadores ainda.</Empty>
          ) : (
            <dl className="grid grid-cols-2 gap-2 md:grid-cols-4 xl:grid-cols-5">
              {Object.entries(r.counters).map(([k, v]) => (
                <Stat key={k} label={labelOf(COUNTER_LABEL, k)} value={<Int value={v} />} />
              ))}
            </dl>
          )}
        </Section>

        <div className="grid gap-4 lg:grid-cols-2">
          <Section title="Uso por provedor / operação" id="usage">
            {r.usage.length === 0 ? (
              <Empty>Nenhuma chamada a provedor externo registrada nesta execução.</Empty>
            ) : (
              <div className="table-wrap">
                <table className="data">
                  <thead>
                    <tr>
                      <th scope="col">Provedor</th>
                      <th scope="col">Operação</th>
                      <th scope="col" className="num">Chamadas</th>
                      <th scope="col" className="num">Pontos</th>
                      <th scope="col" className="num">Falhas</th>
                    </tr>
                  </thead>
                  <tbody>
                    {r.usage.map((u, i) => (
                      <tr key={i}>
                        <th scope="row">{PROVIDER_NAME[u.provider] ?? u.provider}</th>
                        <td>{u.operation}</td>
                        <td className="num"><Int value={u.calls} /></td>
                        <td className="num"><Int value={u.points} /></td>
                        <td className="num"><Int value={u.failures} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>
          <Section title="Fontes indisponíveis" id="unavailable">
            {!r.unavailable_sources || r.unavailable_sources.length === 0 ? (
              <Empty>Nenhuma fonte indisponível registrada.</Empty>
            ) : (
              <ul className="space-y-1 text-sm">
                {r.unavailable_sources.map((s, i) => (
                  <li key={i}>
                    <Badge tone="warn">indisponível</Badge> {show(s)}
                  </li>
                ))}
              </ul>
            )}
          </Section>
        </div>

        <Section title={`Tarefas pendentes (${r.pending_tasks.length})`} id="pending">
          {r.pending_tasks.length === 0 ? (
            <Empty>Sem tarefas pendentes.</Empty>
          ) : (
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {r.pending_tasks.map((t, i) => (
                <li key={i}>{t}</li>
              ))}
            </ul>
          )}
        </Section>

        <Section title="Logs (mais recentes primeiro, até 200)" id="logs">
          {r.logs.length === 0 ? (
            <Empty>Sem logs.</Empty>
          ) : (
            <div className="table-wrap max-h-[480px] overflow-y-auto">
              <table className="data">
                <thead>
                  <tr>
                    <th scope="col">Horário</th>
                    <th scope="col">Nível</th>
                    <th scope="col">Etapa</th>
                    <th scope="col">Mensagem</th>
                  </tr>
                </thead>
                <tbody>
                  {r.logs.map((l, i) => (
                    <tr key={i}>
                      <th scope="row" className="whitespace-nowrap tabular">{fmtDateTime(l.ts)}</th>
                      <td>
                        <Badge tone={l.level === "ERROR" ? "bad" : l.level === "WARNING" ? "warn" : "neutral"}>{l.level}</Badge>
                      </td>
                      <td>{l.stage ?? "—"}</td>
                      <td>{l.message}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Section>

        {r.params && (
          <Section title="Parâmetros" id="params">
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
              {Object.entries(r.params).map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="muted">{k}</dt>
                  <dd className="break-words">{Array.isArray(v) ? v.join(", ") : show(v)}</dd>
                </div>
              ))}
            </dl>
          </Section>
        )}
      </div>
    </>
  );
}
