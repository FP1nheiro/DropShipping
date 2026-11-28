"use client";

import type { ProviderHealth, SettingsResponse } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { fmtDate, fmtNumber } from "@/lib/format";
import { ENV_LABEL, PROVIDER_NAME, labelOf } from "@/lib/labels";
import { PageHeader, Section } from "@/components/Layout";
import { Loading, ErrorView, Empty } from "@/components/StateViews";
import { Badge, LiveValidatedBadge, ProviderStateBadge } from "@/components/Badge";
import { ExternalLink } from "@/components/EvidenceLink";
import { Money } from "@/components/Money";
import { ConfigForm } from "./ConfigForm";
import { Assumptions } from "./Assumptions";
import { ImportWizard } from "./ImportWizard";

export default function SettingsPage() {
  const s = useApi<SettingsResponse>("/settings");
  const providers = useApi<{ items: ProviderHealth[] }>("/providers");

  return (
    <>
      <PageHeader title="Settings / Data Sources" subtitle="Configuração do negócio, hipóteses de custo, conectores, câmbio e importação de dados." />
      <nav aria-label="Seções de configuração" className="mb-4 flex flex-wrap gap-2 text-sm">
        {[
          ["#config", "Negócio"],
          ["#assumptions", "Custos e tributos"],
          ["#environment", "Ambiente"],
          ["#connectors", "Conectores"],
          ["#import", "Importar CSV"],
          ["#fx", "Câmbio"],
        ].map(([h, l]) => (
          <a key={h} href={h} className="btn btn-sm">
            {l}
          </a>
        ))}
      </nav>
      <div className="grid gap-4">
        {s.loading ? (
          <Loading lines={8} />
        ) : s.error ? (
          <ErrorView error={s.error} onRetry={s.reload} />
        ) : s.data ? (
          <>
            <p className="text-sm">
              Capital disponível: <Money value={s.data.available_capital_brl} currency="BRL" />
            </p>
            <ConfigForm key={s.data.config_version} config={s.data.config} version={s.data.config_version} onSaved={s.reload} />
            <Assumptions rows={s.data.assumptions} onSaved={s.reload} />
            <Section title="Ambiente (somente leitura)" id="environment">
              <p className="mb-3 text-sm muted">
                Chaves de API e segredos ficam <strong>apenas no arquivo .env local do backend</strong> — nunca são digitados nem exibidos nesta interface. Aqui aparece só se estão
                configurados. Altere o .env e reinicie a API.
              </p>
              <div className="table-wrap">
                <table className="data" data-testid="environment-table">
                  <tbody>
                    {Object.entries(s.data.environment).map(([k, v]) => (
                      <tr key={k}>
                        <th scope="row">
                          {labelOf(ENV_LABEL, k)} <span className="block text-xs faint">{k}</span>
                        </th>
                        <td>
                          {typeof v === "boolean" ? (
                            <Badge tone={v ? "ok" : "neutral"}>{v ? "sim" : "não"}</Badge>
                          ) : v === "configurada" ? (
                            <Badge tone="ok">configurada</Badge>
                          ) : v === "ausente" ? (
                            <Badge tone="warn">ausente</Badge>
                          ) : (
                            <span className="tabular">{v === null ? "—" : String(v)}</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Section>
          </>
        ) : null}

        <Section title="Conectores" id="connectors">
          {providers.loading ? (
            <Loading lines={5} />
          ) : providers.error ? (
            <ErrorView error={providers.error} onRetry={providers.reload} />
          ) : !providers.data || providers.data.items.length === 0 ? (
            <Empty>Nenhum conector registrado.</Empty>
          ) : (
            <div className="table-wrap">
              <table className="data" data-testid="connectors-table">
                <thead>
                  <tr>
                    <th scope="col">Conector</th>
                    <th scope="col">Estado</th>
                    <th scope="col">Validação</th>
                    <th scope="col">Mensagem</th>
                    <th scope="col">Capacidades</th>
                    <th scope="col">Quota</th>
                    <th scope="col">Alternativa (fallback)</th>
                    <th scope="col">Documentação</th>
                  </tr>
                </thead>
                <tbody>
                  {providers.data.items.map((p) => (
                    <tr key={p.name}>
                      <th scope="row">
                        {PROVIDER_NAME[p.name] ?? p.name}
                        <span className="block text-xs faint">
                          {p.name}
                          {p.paid ? " · pago" : " · gratuito"}
                        </span>
                      </th>
                      <td>
                        <ProviderStateBadge state={p.state} />
                      </td>
                      <td>
                        <LiveValidatedBadge value={p.live_validated} />
                      </td>
                      <td className="min-w-[220px] text-xs">{p.message ?? "—"}</td>
                      <td className="text-xs">{(p.capabilities || []).join(", ") || "—"}</td>
                      <td className="text-xs">
                        {p.quota
                          ? Object.entries(p.quota)
                              .map(([k, v]) => `${k}: ${v === null ? "—" : typeof v === "number" ? fmtNumber(v, 0) : typeof v === "object" ? JSON.stringify(v) : String(v)}`)
                              .join(" · ")
                          : "—"}
                      </td>
                      <td className="min-w-[200px] text-xs">{p.fallback ?? "—"}</td>
                      <td className="text-xs">
                        {(p.docs_urls || []).length === 0 ? (
                          "—"
                        ) : (
                          <ul>
                            {(p.docs_urls || []).map((u) => (
                              <li key={u} className="max-w-[240px] truncate">
                                <ExternalLink href={u}>{u.replace(/^https?:\/\//, "")}</ExternalLink>
                              </li>
                            ))}
                          </ul>
                        )}
                        {p.docs_verified_at && <span className="block faint">docs verificadas em {fmtDate(p.docs_verified_at)}</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Section>

        <ImportWizard onImported={() => void s.reload()} />

        <Section title="Taxas de câmbio" id="fx">
          {s.data && s.data.fx_rates.length === 0 ? (
            <Empty hint="Rode uma pesquisa (BCB PTAX) ou importe o template fx.">Sem taxas de câmbio.</Empty>
          ) : s.data ? (
            <div className="table-wrap">
              <table className="data" data-testid="fx-table">
                <thead>
                  <tr>
                    <th scope="col">Par</th>
                    <th scope="col" className="num">Taxa</th>
                    <th scope="col">Data</th>
                    <th scope="col">Fonte</th>
                  </tr>
                </thead>
                <tbody>
                  {s.data.fx_rates.map((r) => (
                    <tr key={`${r.base}${r.quote}`}>
                      <th scope="row">
                        1 {r.base} = x {r.quote}
                      </th>
                      <td className="num">{fmtNumber(r.rate, 6)}</td>
                      <td>{fmtDate(r.rate_date)}</td>
                      <td>{r.source}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </Section>
      </div>
    </>
  );
}
