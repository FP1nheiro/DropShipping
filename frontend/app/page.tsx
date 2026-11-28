"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import type { Dashboard, Run } from "@/lib/api";
import { api } from "@/lib/api";
import { useApi, toApiError } from "@/lib/useApi";
import { fmtDateTime } from "@/lib/format";
import { COUNTER_LABEL, OPP_STATUS, OPP_STATUS_ORDER, PROVIDER_NAME, TOTALS_LABEL, labelOf } from "@/lib/labels";
import { PageHeader, Section, Stat } from "@/components/Layout";
import { Loading, ErrorView, Empty, ActionMessage } from "@/components/StateViews";
import { LiveValidatedBadge, ProviderStateBadge, RunStatusBadge, Badge } from "@/components/Badge";
import { Money, Int } from "@/components/Money";
import { BarList } from "@/components/Charts";
import type { ApiError } from "@/lib/api";

export default function DashboardPage() {
  const { data, error, loading, reload } = useApi<Dashboard>("/dashboard");
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [actionErr, setActionErr] = useState<ApiError | null>(null);

  async function researchNow() {
    setBusy(true);
    setActionErr(null);
    try {
      const run = await api.post<Run>("/runs", {});
      router.push(`/runs/${run.id}`);
    } catch (e) {
      setActionErr(toApiError(e));
      void reload();
    } finally {
      setBusy(false);
    }
  }

  const conflictRunId =
    actionErr?.status === 409 && actionErr.details && typeof actionErr.details === "object"
      ? (actionErr.details as { run_id?: number }).run_id
      : undefined;

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle="Resumo da execução mais recente, capital e saúde dos conectores."
        actions={
          <>
            <button type="button" className="btn btn-primary" onClick={researchNow} disabled={busy}>
              {busy ? "Iniciando…" : "Pesquisar agora"}
            </button>
            {data?.latest_run && (
              <Link className="btn" href={`/runs/${data.latest_run.id}`}>
                Ver última execução (#{data.latest_run.id})
              </Link>
            )}
          </>
        }
      />
      {actionErr && (
        <div className="mb-4">
          {actionErr.status === 409 ? (
            <ActionMessage kind="error">
              {actionErr.message}.{" "}
              {conflictRunId && <Link href={`/runs/${conflictRunId}`}>Acompanhar execução #{conflictRunId}</Link>}
            </ActionMessage>
          ) : (
            <ErrorView error={actionErr} title="Não foi possível iniciar a pesquisa" />
          )}
        </div>
      )}
      {loading ? (
        <Loading lines={8} />
      ) : error ? (
        <ErrorView error={error} onRetry={reload} />
      ) : data ? (
        <DashboardBody d={data} />
      ) : null}
    </>
  );
}

function DashboardBody({ d }: { d: Dashboard }) {
  const run = d.latest_run;
  const statusItems = OPP_STATUS_ORDER.filter((s) => d.opportunities_by_status[s] !== undefined).map((s) => ({
    label: OPP_STATUS[s]?.label ?? s,
    value: d.opportunities_by_status[s],
  }));
  for (const [k, v] of Object.entries(d.opportunities_by_status)) {
    if (!OPP_STATUS_ORDER.includes(k)) statusItems.push({ label: k, value: v });
  }
  const totalOpps = Object.values(d.opportunities_by_status).reduce((a, b) => a + b, 0);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {d.active_run && (
        <div className="lg:col-span-2">
          <ActionMessage kind="info">
            Execução #{d.active_run.id} em andamento (<RunStatusBadge status={d.active_run.status} /> · etapa {d.active_run.current_stage ?? "—"}).{" "}
            <Link href={`/runs/${d.active_run.id}`}>Acompanhar</Link>
          </ActionMessage>
        </div>
      )}
      <Section title="Última execução concluída" id="latest-run">
        {!run ? (
          <Empty hint="Clique em “Pesquisar agora” ou importe CSVs em Configurações.">Nenhuma execução finalizada ainda.</Empty>
        ) : (
          <>
            <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
              <Link href={`/runs/${run.id}`} className="font-semibold">
                Execução #{run.id}
              </Link>
              <RunStatusBadge status={run.status} />
              <span className="muted">criada em {fmtDateTime(run.created_at)} (America/Recife)</span>
            </div>
            <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {Object.entries(run.counters || {}).map(([k, v]) => (
                <Stat key={k} label={labelOf(COUNTER_LABEL, k)} value={<Int value={v} />} />
              ))}
              <Stat label="Tarefas pendentes" value={<Int value={run.pending_tasks_count} />} />
            </dl>
          </>
        )}
      </Section>

      <Section title="Oportunidades por estado (última execução)" id="by-status">
        {totalOpps === 0 ? (
          <Empty>Sem oportunidades avaliadas na última execução.</Empty>
        ) : (
          <>
            <BarList items={statusItems} title="Oportunidades por estado" />
            <p className="mt-3 text-sm">
              Total avaliado: <strong className="tabular">{totalOpps}</strong> ·{" "}
              <Link href="/products?status=review_ready">ver prontas p/ revisão</Link>
            </p>
          </>
        )}
      </Section>

      <Section title="Capital" id="capital">
        <dl className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          <Stat label="Orçamento" value={<Money value={d.capital.budget_brl} currency="BRL" />} />
          <Stat label="Reserva" value={<Money value={d.capital.reserve_brl} currency="BRL" />} />
          <Stat label="Disponível p/ pedidos" value={<Money value={d.capital.available_brl} currency="BRL" />} />
        </dl>
        <p className="mt-2 text-xs faint">Valores configurados em Configurações; não refletem saldo bancário real.</p>
      </Section>

      <Section title="Totais na base local" id="totals">
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {Object.entries(d.totals).map(([k, v]) => (
            <Stat key={k} label={labelOf(TOTALS_LABEL, k)} value={<Int value={v} />} />
          ))}
        </dl>
      </Section>

      <Section title="Saúde dos conectores" id="providers" actions={<Link href="/settings#connectors" className="text-sm">detalhes</Link>}>
        {d.providers.length === 0 ? (
          <Empty>Nenhum conector registrado.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th scope="col">Conector</th>
                  <th scope="col">Estado</th>
                  <th scope="col">Validação</th>
                </tr>
              </thead>
              <tbody>
                {d.providers.map((p) => (
                  <tr key={p.name}>
                    <th scope="row">{PROVIDER_NAME[p.name] ?? p.name}</th>
                    <td>
                      <ProviderStateBadge state={p.state} />
                    </td>
                    <td>
                      <LiveValidatedBadge value={p.live_validated} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <Section title="Alertas" id="alerts">
        {d.alerts.length === 0 ? (
          <Empty>Nenhum alerta.</Empty>
        ) : (
          <ul className="space-y-2">
            {d.alerts.map((a, i) => (
              <li key={i} className="flex items-start gap-2 text-sm">
                <Badge tone={a.level === "error" ? "bad" : a.level === "warning" ? "warn" : "info"}>
                  {a.level === "warning" ? "atenção" : a.level === "error" ? "erro" : a.level}
                </Badge>
                <span>{a.message}</span>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
