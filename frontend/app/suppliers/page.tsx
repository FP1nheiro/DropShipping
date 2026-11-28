"use client";

import { Suspense, useState } from "react";
import type { FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import type { ApiError, MarketRow, Paged, QuoteResponse, SupplierListing, SupplierRow } from "@/lib/api";
import { api, buildQuery } from "@/lib/api";
import { useApi, toApiError } from "@/lib/useApi";
import { DASH, fmtDateTime } from "@/lib/format";
import { PageHeader, Section, Field } from "@/components/Layout";
import { Loading, ErrorView, Empty, ActionMessage } from "@/components/StateViews";
import { Badge, BoolBadge, LiveValidatedBadge, ProviderStateBadge } from "@/components/Badge";
import { Int, Money } from "@/components/Money";
import { EvidenceLink, ExternalLink } from "@/components/EvidenceLink";
import { Pagination, TableWrap } from "@/components/Table";
import Link from "next/link";

export default function SuppliersPage() {
  return (
    <Suspense fallback={<Loading lines={8} />}>
      <Inner />
    </Suspense>
  );
}

function Inner() {
  const sp = useSearchParams();
  const router = useRouter();
  const { data, error, loading, reload } = useApi<{ items: SupplierRow[] }>("/suppliers");
  const selectedId = sp.get("supplier") ? Number(sp.get("supplier")) : data?.items[0]?.id ?? null;
  const page = Math.max(1, Number(sp.get("page") || "1") || 1);

  return (
    <>
      <PageHeader title="Supplier Finder" subtitle="Fornecedores, armazéns, variantes, estoque e cotações de frete por CEP." />
      {loading ? (
        <Loading lines={6} />
      ) : error ? (
        <ErrorView error={error} onRetry={reload} />
      ) : !data || data.items.length === 0 ? (
        <Empty hint="Importe um CSV de produtos em Configurações ou habilite a CJ no .env do backend.">Nenhum fornecedor cadastrado.</Empty>
      ) : (
        <div className="grid gap-4">
          <Section title="Fornecedores" id="suppliers">
            <TableWrap>
              <table className="data" data-testid="suppliers-table">
                <thead>
                  <tr>
                    <th scope="col">Fornecedor</th>
                    <th scope="col">Provedor</th>
                    <th scope="col" className="num">Ofertas</th>
                    <th scope="col">Origens</th>
                    <th scope="col">Armazéns c/ estoque</th>
                    <th scope="col">Última cotação</th>
                    <th scope="col">Site</th>
                    <th scope="col"><span className="sr-only">Ações</span></th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((s) => (
                    <tr key={s.id} aria-selected={s.id === selectedId}>
                      <th scope="row">{s.name}</th>
                      <td>{s.provider}</td>
                      <td className="num"><Int value={s.listings} /></td>
                      <td>{s.origin_countries.join(", ") || DASH}</td>
                      <td>{s.stock_countries.join(", ") || DASH}</td>
                      <td className="whitespace-nowrap">{fmtDateTime(s.last_quote_at)}</td>
                      <td><ExternalLink href={s.url}>abrir</ExternalLink></td>
                      <td>
                        {s.id === selectedId ? (
                          <Badge tone="accent">selecionado</Badge>
                        ) : (
                          <button type="button" className="btn btn-sm" onClick={() => router.replace(`/suppliers${buildQuery({ supplier: s.id })}`, { scroll: false })}>
                            Ver ofertas
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          </Section>
          {selectedId && (
            <Listings
              supplier={data.items.find((s) => s.id === selectedId)}
              supplierId={selectedId}
              page={page}
              onPage={(p) => router.replace(`/suppliers${buildQuery({ supplier: selectedId, page: p })}`, { scroll: false })}
            />
          )}
        </div>
      )}
    </>
  );
}

function Listings({ supplier, supplierId, page, onPage }: { supplier?: SupplierRow; supplierId: number; page: number; onPage: (p: number) => void }) {
  const { data, error, loading, reload } = useApi<Paged<SupplierListing>>(`/suppliers/${supplierId}/listings${buildQuery({ page, page_size: 10 })}`);
  const [quoting, setQuoting] = useState<number | null>(null);
  return (
    <Section title={`Ofertas de ${supplier?.name ?? `fornecedor #${supplierId}`}`} id="listings">
      {loading ? (
        <Loading lines={6} />
      ) : error ? (
        <ErrorView error={error} onRetry={reload} />
      ) : !data || data.total === 0 ? (
        <Empty>Sem ofertas para este fornecedor.</Empty>
      ) : (
        <div className="space-y-4">
          {data.items.map((l) => (
            <article key={l.id} className="rounded-md border border-line bg-surface-2 p-3" data-testid="listing">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold">
                    <Link href={`/products/${l.product_id}`}>{l.product}</Link>
                  </h3>
                  <p className="text-xs muted">
                    SKU {l.variant_sku} · ID {l.external_id ?? DASH}
                    {l.external_variant_id ? ` / ${l.external_variant_id}` : ""} · origem {l.origin_country ?? DASH} · atualizado {fmtDateTime(l.updated_at)} ·{" "}
                    <ExternalLink href={l.url}>página</ExternalLink>
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-3 text-sm">
                  <span>
                    Preço: <Money value={l.price} currency={l.currency} />
                  </span>
                  <span>
                    Estoque:{" "}
                    {l.stock ? (
                      <>
                        <Int value={l.stock.quantity} /> em {l.stock.country_code ?? "?"} <span className="text-xs faint">({fmtDateTime(l.stock.collected_at)})</span>
                      </>
                    ) : (
                      <span className="faint">sem dados</span>
                    )}
                  </span>
                  <button type="button" className="btn btn-sm" aria-expanded={quoting === l.id} onClick={() => setQuoting(quoting === l.id ? null : l.id)}>
                    Solicitar nova cotação
                  </button>
                </div>
              </div>
              {quoting === l.id && <QuoteRequest listing={l} onDone={reload} />}
              <div className="mt-3">
                {l.quotes.length === 0 ? (
                  <p className="text-sm faint">Sem cotações de frete para esta oferta.</p>
                ) : (
                  <div className="table-wrap">
                    <table className="data">
                      <caption>Últimas cotações (até 10)</caption>
                      <thead>
                        <tr>
                          <th scope="col">Destino</th>
                          <th scope="col">CEP</th>
                          <th scope="col">Método</th>
                          <th scope="col" className="num">Qtd.</th>
                          <th scope="col" className="num">Custo</th>
                          <th scope="col" className="num">Prazo</th>
                          <th scope="col">Rastreio</th>
                          <th scope="col">Coletado</th>
                          <th scope="col">Válido até</th>
                          <th scope="col">Evidência</th>
                        </tr>
                      </thead>
                      <tbody>
                        {l.quotes.map((q) => (
                          <tr key={q.id}>
                            <th scope="row">{q.dest_country}</th>
                            <td>{q.postcode ?? DASH}</td>
                            <td>{q.method ?? DASH}</td>
                            <td className="num"><Int value={q.quantity} /></td>
                            <td className="num"><Money value={q.cost} currency={q.currency} /></td>
                            <td className="num">{q.days_min ?? DASH}–{q.days_max ?? DASH} d</td>
                            <td><BoolBadge value={q.tracking} /></td>
                            <td className="whitespace-nowrap">{fmtDateTime(q.collected_at)}</td>
                            <td className="whitespace-nowrap">{fmtDateTime(q.valid_until)}</td>
                            <td><EvidenceLink id={q.evidence_id} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </article>
          ))}
          <Pagination page={data.page} pageSize={data.page_size} total={data.total} onPage={onPage} />
        </div>
      )}
    </Section>
  );
}

function QuoteRequest({ listing, onDone }: { listing: SupplierListing; onDone: () => void }) {
  const markets = useApi<{ items: MarketRow[] }>("/markets");
  const [dest, setDest] = useState("US");
  const [postcode, setPostcode] = useState("");
  const [qty, setQty] = useState("1");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<QuoteResponse | null>(null);
  const [result, setResult] = useState<QuoteResponse | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const reps = markets.data?.items.find((m) => m.code === dest)?.representative_postcodes || [];

  const body = (dry: boolean) => ({ listing_id: listing.id, dest_country: dest, postcode: postcode.trim() || null, quantity: Number(qty) || 1, dry_run: dry });

  async function doPreview(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    setPreview(null);
    setResult(null);
    try {
      setPreview(await api.post<QuoteResponse>("/shipping/quote", body(true)));
    } catch (e2) {
      setErr(toApiError(e2));
    } finally {
      setBusy(false);
    }
  }
  async function confirm() {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<QuoteResponse>("/shipping/quote", body(false));
      setResult(r);
      setPreview(null);
      if (r.quotes?.length) onDone();
    } catch (e2) {
      setErr(toApiError(e2));
    } finally {
      setBusy(false);
    }
  }

  const id = `q-${listing.id}`;
  return (
    <div className="mt-3 rounded-md border border-line-strong bg-surface p-3" data-testid="quote-request">
      <form onSubmit={doPreview} className="grid gap-3 sm:grid-cols-[160px_200px_100px_auto] sm:items-end">
        <Field id={`${id}-dest`} label="País de destino">
          <select id={`${id}-dest`} className="select" value={dest} onChange={(e) => setDest(e.target.value)}>
            {(markets.data?.items || [{ code: "US", name: "Estados Unidos" } as MarketRow]).map((m) => (
              <option key={m.code} value={m.code}>
                {m.code} — {m.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id={`${id}-pc`} label="CEP / postcode" help={reps.length ? `Representativos: ${reps.join(", ")} (vazio = primeiro)` : undefined}>
          <input id={`${id}-pc`} className="input" value={postcode} maxLength={20} onChange={(e) => setPostcode(e.target.value)} />
        </Field>
        <Field id={`${id}-qty`} label="Quantidade">
          <input id={`${id}-qty`} className="input" type="number" min={1} max={100} value={qty} onChange={(e) => setQty(e.target.value)} />
        </Field>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy && !preview ? "Consultando…" : "Prévia (sem consumir quota)"}
        </button>
      </form>
      <div className="mt-3 space-y-2" aria-live="polite">
        {err && <ErrorView error={err} title="Cotação não realizada" />}
        {preview && (
          <div className="space-y-2 text-sm" data-testid="quote-preview">
            {preview.message && (
              <ActionMessage kind={preview.supported ? "info" : "error"}>
                {preview.supported ? "" : "Não suportado agora: "}
                {preview.message}
              </ActionMessage>
            )}
            {preview.estimate ? (
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
                <dt className="muted">Provedor</dt>
                <dd>{preview.estimate.provider}</dd>
                <dt className="muted">Estado</dt>
                <dd><ProviderStateBadge state={preview.estimate.state} /></dd>
                <dt className="muted">Pontos estimados</dt>
                <dd className="tabular">{preview.estimate.points_estimated}</dd>
                <dt className="muted">Quota</dt>
                <dd className="text-xs">
                  {preview.estimate.quota
                    ? Object.entries(preview.estimate.quota).map(([k, v]) => `${k}: ${v === null ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" · ")
                    : "sem informação de quota"}
                </dd>
                <dt className="muted">Validação</dt>
                <dd><LiveValidatedBadge value={preview.estimate.live_validated} /></dd>
              </dl>
            ) : (
              <p className="faint">Sem estimativa de quota para este fornecedor.</p>
            )}
            {preview.supported && preview.estimate?.state === "ready" && (
              <button type="button" className="btn btn-primary" onClick={confirm} disabled={busy}>
                {busy ? "Cotando…" : `Confirmar cotação (consome ~${preview.estimate.points_estimated} pontos)`}
              </button>
            )}
          </div>
        )}
        {result && (
          <ActionMessage kind={result.quotes?.length ? "ok" : "info"}>
            {result.quotes?.length ? `${result.quotes.length} cotação(ões) salva(s). Tabela atualizada.` : result.message || "Nenhuma opção de frete retornada."}
          </ActionMessage>
        )}
      </div>
    </div>
  );
}
