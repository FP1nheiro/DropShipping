"use client";

import Link from "next/link";
import type { MarketRow } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { PageHeader } from "@/components/Layout";
import { Loading, ErrorView, Empty } from "@/components/StateViews";
import { Badge } from "@/components/Badge";
import { Int, Money, Percent, Score } from "@/components/Money";
import { ExternalLink } from "@/components/EvidenceLink";
import { TableWrap } from "@/components/Table";

export default function MarketsPage() {
  const { data, error, loading, reload } = useApi<{ items: MarketRow[]; run_id: number | null; note: string }>("/markets");
  return (
    <>
      <PageHeader
        title="Country Intelligence"
        subtitle={data?.run_id ? `Comparação por mercado com base na execução #${data.run_id} e nos dados importados.` : "Comparação por mercado."}
      />
      {loading ? (
        <Loading lines={10} />
      ) : error ? (
        <ErrorView error={error} onRetry={reload} />
      ) : !data || data.items.length === 0 ? (
        <Empty>Sem mercados cadastrados.</Empty>
      ) : (
        <>
          {data.note && (
            <p className="mb-3 text-sm">
              <Badge tone="info">nota</Badge> {data.note}
            </p>
          )}
          <TableWrap label="Tabela de mercados">
            <table className="data" data-testid="markets-table">
              <caption>
                Margem = mediana pré-ads; preço concorrente = mediana dos valores registrados, sem conversão de moeda; frete em USD. Tributo em fração do preço (hipótese configurada).
              </caption>
              <thead>
                <tr>
                  <th scope="col">Mercado</th>
                  <th scope="col">Idioma(s)</th>
                  <th scope="col">Moeda</th>
                  <th scope="col" className="num">Produtos c/ sinal de demanda</th>
                  <th scope="col" className="num">Oportunidades avaliadas</th>
                  <th scope="col" className="num">Prontas p/ revisão</th>
                  <th scope="col" className="num">Margem mediana</th>
                  <th scope="col" className="num">Confiança média</th>
                  <th scope="col" className="num">Ofertas concorrentes</th>
                  <th scope="col" className="num">Preço concorrente (mediana, moeda das ofertas)</th>
                  <th scope="col" className="num">Cotações de frete</th>
                  <th scope="col" className="num">Frete mediano (USD)</th>
                  <th scope="col" className="num">Tributo</th>
                  <th scope="col">Fonte do tributo</th>
                  <th scope="col" className="num">Regulatório verificado</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((m) => (
                  <tr key={m.code} data-testid="market-row">
                    <th scope="row" className="whitespace-nowrap">
                      <Link href={`/products?market=${m.code}`}>{m.code}</Link> <span className="muted">{m.name}</span>
                      {!m.enabled && (
                        <span className="ml-1">
                          <Badge tone="neutral">desativado</Badge>
                        </span>
                      )}
                    </th>
                    <td>{m.languages.join(", ") || "—"}</td>
                    <td>{m.currency}</td>
                    <td className="num"><Int value={m.products_with_demand_signal} /></td>
                    <td className="num"><Int value={m.opportunities_evaluated} /></td>
                    <td className="num"><Int value={m.review_ready} /></td>
                    <td className="num"><Percent value={m.median_margin_pre_ads} /></td>
                    <td className="num"><Score value={m.mean_confidence} /></td>
                    <td className="num"><Int value={m.competitor_offers} /></td>
                    <td className="num" title={m.competitor_offers_without_fx ? `${m.competitor_offers_without_fx} oferta(s) sem câmbio excluída(s)` : undefined}><Money value={m.median_competitor_price} currency={m.median_competitor_price_currency} /></td>
                    <td className="num"><Int value={m.shipping_quotes} /></td>
                    <td className="num"><Money value={m.median_shipping_usd} currency="USD" /></td>
                    <td className="num"><Percent value={m.collected_tax_rate} /></td>
                    <td className="max-w-[180px] break-all text-xs">{m.tax_source ? <ExternalLink href={m.tax_source}>fonte</ExternalLink> : <span className="faint">sem fonte</span>}</td>
                    <td className="num">
                      {m.regulatory_checked}/{m.regulatory_total}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
          <p className="mt-2 text-xs faint">Sem mapa de participação: as fontes disponíveis medem interesse/buscas, não vendas.</p>
        </>
      )}
    </>
  );
}
