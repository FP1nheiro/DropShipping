"use client";

import type { ProductDetail } from "@/lib/api";
import { DASH, fmtDate, fmtDateTime, fmtInt, fmtMoney, fmtNumber } from "@/lib/format";
import { Section } from "@/components/Layout";
import { Badge, BoolBadge } from "@/components/Badge";
import { Money, Int, Num } from "@/components/Money";
import { EvidenceLink, ExternalLink } from "@/components/EvidenceLink";
import { Empty } from "@/components/StateViews";
import { LineChart } from "@/components/Charts";

function T({ children, caption }: { children: React.ReactNode; caption?: string }) {
  return (
    <div className="table-wrap">
      <table className="data">
        {caption && <caption>{caption}</caption>}
        {children}
      </table>
    </div>
  );
}

export function ProductData({ p, market }: { p: ProductDetail; market: string | null }) {
  const listingLabel = (id: number) => {
    const l = p.listings.find((x) => x.id === id);
    return l ? `${l.supplier} · ${l.variant_sku}` : `listing ${id}`;
  };
  const priceByListing = groupBy(p.price_history, (x) => String(x.listing_id));
  const invByListing = groupBy(p.inventory_history, (x) => `${x.listing_id}|${x.country_code ?? ""}`);

  return (
    <>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <Section title="Produto" id="product">
          {p.image_url ? (
            <figure className="mb-3">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={p.image_url} alt={`Foto de ${p.name}`} referrerPolicy="no-referrer" loading="lazy" className="max-h-56 rounded border border-line object-contain" />
              <figcaption className="mt-1 text-xs faint">Origem da imagem: {p.image_source ?? "não informada"}</figcaption>
            </figure>
          ) : (
            <p className="mb-3 text-sm faint">Sem imagem autorizada.</p>
          )}
          {p.description && <p className="mb-3 text-sm">{p.description}</p>}
          <h3 className="mb-1 text-sm font-semibold">Palavras-chave</h3>
          {p.keywords.length ? (
            <ul className="flex flex-wrap gap-1">
              {p.keywords.map((k) => (
                <li key={k.term + k.language}>
                  <Badge tone="neutral">
                    {k.term}
                    {k.language ? ` (${k.language})` : ""}
                  </Badge>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm faint">sem dados</p>
          )}
        </Section>

        <Section title="Variantes" id="variants">
          {p.variants.length === 0 ? (
            <Empty>Sem variantes.</Empty>
          ) : (
            <T>
              <thead>
                <tr>
                  <th scope="col">SKU</th>
                  <th scope="col">Nome</th>
                  <th scope="col">Atributos</th>
                  <th scope="col" className="num">Peso (g)</th>
                </tr>
              </thead>
              <tbody>
                {p.variants.map((v) => (
                  <tr key={v.id}>
                    <th scope="row">{v.sku}</th>
                    <td>{v.name ?? DASH}</td>
                    <td>{v.attributes && Object.keys(v.attributes).length ? Object.entries(v.attributes).map(([k, x]) => `${k}: ${String(x)}`).join(" · ") : DASH}</td>
                    <td className="num">
                      <Num value={v.weight_g} digits={0} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </T>
          )}
        </Section>
      </div>

      <Section title="Comparativo de fornecedores" id="listings">
        {p.listings.length === 0 ? (
          <Empty>Sem ofertas de fornecedor.</Empty>
        ) : (
          <T>
            <thead>
              <tr>
                <th scope="col">Fornecedor</th>
                <th scope="col">Variante</th>
                <th scope="col">ID externo</th>
                <th scope="col">Origem</th>
                <th scope="col" className="num">Preço</th>
                <th scope="col">Evidência</th>
                <th scope="col">Atualizado</th>
                <th scope="col">Link</th>
              </tr>
            </thead>
            <tbody>
              {p.listings.map((l) => (
                <tr key={l.id}>
                  <th scope="row">
                    {l.supplier} <span className="block text-xs faint">{l.provider}</span>
                  </th>
                  <td>{l.variant_sku}</td>
                  <td className="text-xs">
                    {l.external_id ?? DASH}
                    {l.external_variant_id ? ` / ${l.external_variant_id}` : ""}
                  </td>
                  <td>{l.origin_country ?? DASH}</td>
                  <td className="num">
                    <Money value={l.price} currency={l.currency} />
                  </td>
                  <td>
                    <EvidenceLink id={l.price_evidence_id} />
                  </td>
                  <td className="whitespace-nowrap">{fmtDateTime(l.updated_at)}</td>
                  <td>
                    <ExternalLink href={l.url}>abrir</ExternalLink>
                  </td>
                </tr>
              ))}
            </tbody>
          </T>
        )}
      </Section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Histórico de preço do fornecedor" id="price-history">
          {p.price_history.length === 0 ? (
            <Empty>Sem histórico de preço.</Empty>
          ) : (
            <div className="space-y-4">
              {Object.entries(priceByListing).map(([lid, rows]) => (
                <div key={lid}>
                  <LineChart
                    title={`${listingLabel(Number(lid))} — preço (${rows[0].currency})`}
                    yLabel={`Preço (${rows[0].currency})`}
                    points={rows.map((r) => ({ x: r.collected_at, y: r.price }))}
                    formatY={(n) => fmtMoney(n, rows[0].currency)}
                  />
                  <T>
                    <thead>
                      <tr>
                        <th scope="col">Coletado</th>
                        <th scope="col" className="num">Preço</th>
                        <th scope="col">Evidência</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r, i) => (
                        <tr key={i}>
                          <th scope="row">{fmtDateTime(r.collected_at)}</th>
                          <td className="num">
                            <Money value={r.price} currency={r.currency} />
                          </td>
                          <td>
                            <EvidenceLink id={r.evidence_id} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </T>
                </div>
              ))}
            </div>
          )}
        </Section>
        <Section title="Histórico de estoque" id="inventory-history">
          {p.inventory_history.length === 0 ? (
            <Empty>Sem histórico de estoque.</Empty>
          ) : (
            <div className="space-y-4">
              {Object.entries(invByListing).map(([key, rows]) => (
                <div key={key}>
                  <LineChart
                    title={`${listingLabel(rows[0].listing_id)} — estoque em ${rows[0].country_code ?? "?"} (unidades)`}
                    yLabel="Unidades"
                    points={rows.map((r) => ({ x: r.collected_at, y: r.quantity }))}
                    formatY={(n) => fmtInt(n)}
                  />
                  <T>
                    <thead>
                      <tr>
                        <th scope="col">Coletado</th>
                        <th scope="col">Armazém</th>
                        <th scope="col" className="num">Quantidade</th>
                        <th scope="col">Evidência</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r, i) => (
                        <tr key={i}>
                          <th scope="row">{fmtDateTime(r.collected_at)}</th>
                          <td>{r.country_code ?? DASH}</td>
                          <td className="num">
                            <Int value={r.quantity} />
                          </td>
                          <td>
                            <EvidenceLink id={r.evidence_id} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </T>
                </div>
              ))}
            </div>
          )}
        </Section>
      </div>

      <Section title="Cotações de frete" id="shipping">
        {p.shipping_quotes.length === 0 ? (
          <Empty>Sem cotações de frete.</Empty>
        ) : (
          <T caption={market ? `Linhas de ${market} aparecem primeiro.` : undefined}>
            <thead>
              <tr>
                <th scope="col">Destino</th>
                <th scope="col">CEP</th>
                <th scope="col">Método</th>
                <th scope="col">Variante</th>
                <th scope="col" className="num">Custo</th>
                <th scope="col" className="num">Prazo (dias)</th>
                <th scope="col" className="num">Processamento</th>
                <th scope="col">Rastreio</th>
                <th scope="col">Tributos</th>
                <th scope="col">Coletado</th>
                <th scope="col">Válido até</th>
                <th scope="col">Evidência</th>
              </tr>
            </thead>
            <tbody>
              {[...p.shipping_quotes]
                .sort((a, b) => Number(b.dest_country === market) - Number(a.dest_country === market))
                .map((q) => (
                  <tr key={q.id}>
                    <th scope="row">{q.dest_country}</th>
                    <td>{q.postcode ?? DASH}</td>
                    <td>{q.method ?? DASH}</td>
                    <td className="text-xs">{listingLabel(q.listing_id)}</td>
                    <td className="num">
                      <Money value={q.cost} currency={q.currency} />
                    </td>
                    <td className="num">
                      {q.days_min ?? DASH}–{q.days_max ?? DASH}
                    </td>
                    <td className="num">
                      <Int value={q.processing_days} />
                    </td>
                    <td>
                      <BoolBadge value={q.tracking} />
                    </td>
                    <td>{q.tax_status ?? DASH}</td>
                    <td className="whitespace-nowrap">{fmtDateTime(q.collected_at)}</td>
                    <td className="whitespace-nowrap">{fmtDateTime(q.valid_until)}</td>
                    <td>
                      <EvidenceLink id={q.evidence_id} />
                    </td>
                  </tr>
                ))}
            </tbody>
          </T>
        )}
      </Section>

      <Section title="Preços de concorrentes" id="competitors">
        {p.competitors.length === 0 ? (
          <Empty>Sem ofertas de concorrentes registradas.</Empty>
        ) : (
          <T>
            <thead>
              <tr>
                <th scope="col">País</th>
                <th scope="col">Vendedor</th>
                <th scope="col" className="num">Preço</th>
                <th scope="col" className="num">Frete</th>
                <th scope="col" className="num">Qtd. no kit</th>
                <th scope="col">Inclui tributo</th>
                <th scope="col">Observado</th>
                <th scope="col">Evidência</th>
                <th scope="col">Link</th>
              </tr>
            </thead>
            <tbody>
              {p.competitors.map((c) => (
                <tr key={c.id}>
                  <th scope="row">{c.market}</th>
                  <td>{c.seller ?? DASH}</td>
                  <td className="num">
                    <Money value={c.price} currency={c.currency} />
                  </td>
                  <td className="num">
                    <Money value={c.shipping_price} currency={c.currency} />
                  </td>
                  <td className="num">
                    <Int value={c.bundle_qty} />
                  </td>
                  <td>
                    <BoolBadge value={c.includes_tax} />
                  </td>
                  <td className="whitespace-nowrap">{fmtDateTime(c.observed_at)}</td>
                  <td>
                    <EvidenceLink id={c.evidence_id} />
                  </td>
                  <td>
                    <ExternalLink href={c.url}>abrir</ExternalLink>
                  </td>
                </tr>
              ))}
            </tbody>
          </T>
        )}
      </Section>

      <Section title="Sinais de demanda (Keyword Planner e similares)" id="signals">
        <p className="mb-2 text-xs faint">Buscas estimadas ≠ vendas. Competição de anúncios ≠ saturação de mercado.</p>
        {p.signals.length === 0 ? (
          <Empty>Sem sinais de demanda importados.</Empty>
        ) : (
          <T>
            <thead>
              <tr>
                <th scope="col">País</th>
                <th scope="col">Termo</th>
                <th scope="col">Métrica</th>
                <th scope="col" className="num">Valor</th>
                <th scope="col">Período</th>
                <th scope="col">Detalhes</th>
                <th scope="col">Fonte</th>
                <th scope="col">Evidência</th>
              </tr>
            </thead>
            <tbody>
              {p.signals.map((s) => (
                <tr key={s.id}>
                  <th scope="row">{s.market}</th>
                  <td>{s.term}</td>
                  <td className="text-xs">{s.metric}</td>
                  <td className="num">
                    <Num value={s.value} digits={0} suffix={s.unit ?? undefined} />
                  </td>
                  <td className="whitespace-nowrap text-xs">
                    {fmtDate(s.period_start)} – {fmtDate(s.period_end)}
                  </td>
                  <td className="text-xs">
                    {s.extra ? Object.entries(s.extra).map(([k, v]) => `${k}: ${String(v)}`).join(" · ") : DASH}
                    {s.methodology && <span className="block faint">{s.methodology}</span>}
                  </td>
                  <td className="text-xs">{s.source ?? DASH}</td>
                  <td>
                    <EvidenceLink id={s.evidence_id} />
                  </td>
                </tr>
              ))}
            </tbody>
          </T>
        )}
      </Section>

      <Section title="Google Trends" id="trends">
        <p className="mb-2 text-sm">
          <Badge tone="info">interesse relativo 0–100, não é volume de vendas</Badge>
        </p>
        {p.trends.length === 0 ? (
          <Empty>Sem séries de Trends importadas.</Empty>
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            {p.trends.map((t) => {
              const [mk, term, qid] = t.key.split("|");
              return (
                <LineChart
                  key={t.key}
                  title={`${mk} · “${term}” · consulta ${qid || DASH} — interesse relativo 0–100, não é volume de vendas`}
                  yLabel="Interesse relativo (0–100)"
                  yMin={0}
                  yMax={100}
                  formatY={(n) => fmtNumber(n, 0)}
                  points={t.points.map((pt) => ({ x: pt.date, y: pt.below_one ? 0 : pt.value, note: pt.below_one ? "<1" : undefined }))}
                  showTable={false}
                />
              );
            })}
          </div>
        )}
      </Section>

      <Section title="Anúncios observados" id="ads">
        <p className="mb-2 text-xs faint">Anúncio público observado ≠ venda.</p>
        {p.ads.length === 0 ? (
          <Empty>Sem anúncios registrados.</Empty>
        ) : (
          <T>
            <thead>
              <tr>
                <th scope="col">Plataforma</th>
                <th scope="col">País</th>
                <th scope="col">Anunciante</th>
                <th scope="col">Primeira vez</th>
                <th scope="col">Última vez</th>
                <th scope="col">Estado</th>
                <th scope="col">Evidência</th>
                <th scope="col">Link</th>
              </tr>
            </thead>
            <tbody>
              {p.ads.map((a) => (
                <tr key={a.id}>
                  <th scope="row">{a.platform}</th>
                  <td>{a.market ?? DASH}</td>
                  <td>{a.advertiser ?? DASH}</td>
                  <td>{fmtDate(a.first_seen)}</td>
                  <td>{fmtDate(a.last_seen)}</td>
                  <td>
                    <Badge tone={a.status === "active" ? "ok" : "neutral"}>{a.status === "active" ? "ativo" : a.status === "inactive" ? "inativo" : a.status ?? DASH}</Badge>
                  </td>
                  <td>
                    <EvidenceLink id={a.evidence_id} />
                  </td>
                  <td>
                    <ExternalLink href={a.url}>abrir</ExternalLink>
                  </td>
                </tr>
              ))}
            </tbody>
          </T>
        )}
      </Section>
    </>
  );
}

function groupBy<T>(xs: T[], key: (x: T) => string): Record<string, T[]> {
  const out: Record<string, T[]> = {};
  for (const x of xs) (out[key(x)] ||= []).push(x);
  return out;
}
