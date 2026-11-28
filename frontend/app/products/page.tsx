"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import type { MarketRow, OpportunitySummary, Paged, SupplierRow } from "@/lib/api";
import { buildQuery, reportUrl } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { fmtDateTime, fmtRelative, normalizeDecimalInput } from "@/lib/format";
import { OPP_STATUS, OPP_STATUS_ORDER } from "@/lib/labels";
import { PageHeader, Field } from "@/components/Layout";
import { Loading, ErrorView, Empty, NoResults } from "@/components/StateViews";
import { PriceBasisBadge, StatusBadge } from "@/components/Badge";
import { Int, Money, Percent, Score } from "@/components/Money";
import { Pagination, SortHeader, TableWrap } from "@/components/Table";

const FILTER_KEYS = ["market", "status", "category", "min_margin", "max_delivery", "max_cost_usd", "supplier", "q"] as const;
const PAGE_SIZE = 25;

export default function ProductsPage() {
  return (
    <Suspense fallback={<Loading lines={10} />}>
      <ProductsInner />
    </Suspense>
  );
}

function ProductsInner() {
  const sp = useSearchParams();
  const router = useRouter();
  const sort = sp.get("sort") || "score_adjusted";
  const order = (sp.get("order") === "asc" ? "asc" : "desc") as "asc" | "desc";
  const page = Math.max(1, Number(sp.get("page") || "1") || 1);

  const params: Record<string, string> = {};
  for (const k of FILTER_KEYS) {
    const v = sp.get(k);
    if (v) params[k] = v;
  }
  const hasFilters = Object.keys(params).length > 0;
  const query = buildQuery({ ...params, sort, order, page, page_size: PAGE_SIZE });
  const { data, error, loading, reload, fetching } = useApi<Paged<OpportunitySummary> & { run_id: number | null }>(`/opportunities${query}`);

  function setUrl(next: Record<string, string | number | null | undefined>, resetPage = true) {
    const cur: Record<string, string> = {};
    sp.forEach((v, k) => (cur[k] = v));
    const merged: Record<string, string | number | null | undefined> = { ...cur, ...next };
    if (resetPage && !("page" in next)) delete merged.page;
    router.replace(`/products${buildQuery(merged)}`, { scroll: false });
  }

  function onSort(field: string) {
    if (field === sort) setUrl({ order: order === "desc" ? "asc" : "desc" });
    else setUrl({ sort: field, order: "desc" });
  }

  return (
    <>
      <PageHeader
        title="Winning Products"
        subtitle="Oportunidades (produto × país) da execução mais recente, com score, confiança e proveniência."
        actions={
          data?.run_id ? (
            <a className="btn" href={reportUrl(data.run_id, "csv")} download>
              Exportar CSV (execução #{data.run_id})
            </a>
          ) : null
        }
      />
      <Filters key={sp.toString()} current={params} onApply={(f) => setUrl({ ...Object.fromEntries(FILTER_KEYS.map((k) => [k, null])), ...f })} />
      <div className="mt-4" aria-busy={fetching}>
        {loading ? (
          <Loading lines={10} />
        ) : error ? (
          <ErrorView error={error} onRetry={reload} />
        ) : !data || data.run_id === null ? (
          <Empty hint="Rode uma pesquisa em Runs & Reports ou importe CSVs.">Sem dados: nenhuma execução finalizada.</Empty>
        ) : data.total === 0 ? (
          hasFilters ? (
            <NoResults onClear={() => router.replace("/products")} />
          ) : (
            <Empty>Sem oportunidades na execução #{data.run_id}.</Empty>
          )
        ) : (
          <>
            <TableWrap label="Tabela de oportunidades">
              <table className="data" data-testid="opportunities-table">
                <caption>
                  Execução #{data.run_id} · {data.total} oportunidade(s){hasFilters ? " com os filtros aplicados" : ""}. Valores na moeda original.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">
                      <span className="sr-only">Imagem</span>
                    </th>
                    <th scope="col">Produto</th>
                    <th scope="col">País</th>
                    <SortHeader label="Preço sugerido" field="price" sort={sort} order={order} onSort={onSort} numeric />
                    <th scope="col">Base do preço</th>
                    <SortHeader label="Custo total (USD)" field="cost" sort={sort} order={order} onSort={onSort} numeric />
                    <SortHeader label="Contribuição (USD)" field="contribution" sort={sort} order={order} onSort={onSort} numeric />
                    <SortHeader label="Margem" field="margin" sort={sort} order={order} onSort={onSort} numeric />
                    <SortHeader label="Prazo (dias)" field="delivery" sort={sort} order={order} onSort={onSort} numeric />
                    <SortHeader label="Score" field="score_adjusted" sort={sort} order={order} onSort={onSort} numeric />
                    <SortHeader label="Confiança" field="confidence" sort={sort} order={order} onSort={onSort} numeric />
                    <th scope="col" className="num">
                      Cobertura
                    </th>
                    <th scope="col">Estado</th>
                    <th scope="col">Atualidade</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((o) => (
                    <OppRow key={o.id} o={o} onOpen={() => router.push(`/products/${o.product_id}?market=${o.market}`)} />
                  ))}
                </tbody>
              </table>
            </TableWrap>
            <Pagination page={data.page} pageSize={data.page_size} total={data.total} onPage={(p) => setUrl({ page: p }, false)} />
          </>
        )}
      </div>
    </>
  );
}

function OppRow({ o, onOpen }: { o: OpportunitySummary; onOpen: () => void }) {
  const href = `/products/${o.product_id}?market=${o.market}`;
  return (
    <tr
      data-testid="opp-row"
      data-market={o.market}
      className="cursor-pointer"
      onClick={(e) => {
        if ((e.target as HTMLElement).closest("a,button")) return;
        onOpen();
      }}
    >
      <td>
        {o.product?.image_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={o.product.image_url}
            alt=""
            width={40}
            height={40}
            loading="lazy"
            referrerPolicy="no-referrer"
            className="h-10 w-10 rounded object-cover"
            title={o.product.image_source ? `Imagem: ${o.product.image_source}` : undefined}
          />
        ) : (
          <span className="block h-10 w-10 rounded bg-surface-2" aria-hidden="true" />
        )}
      </td>
      <th scope="row" className="min-w-[200px]">
        <Link href={href}>{o.product?.name ?? `Produto #${o.product_id}`}</Link>
        <span className="block text-xs faint">
          {o.product?.category ?? "sem categoria"} · {o.supplier?.name ?? "—"} {o.variant_sku ? `· ${o.variant_sku}` : ""}
        </span>
      </th>
      <td>{o.market}</td>
      <td className="num">
        <Money value={o.suggested_price} currency={o.price_currency} />
      </td>
      <td>
        <PriceBasisBadge basis={o.price_basis} />
      </td>
      <td className="num">
        <Money value={o.landed_cost_usd} currency="USD" />
      </td>
      <td className="num">
        <Money value={o.contribution_pre_ads} currency="USD" />
      </td>
      <td className="num">
        <Percent value={o.margin_pre_ads} />
      </td>
      <td className="num">
        <Int value={o.delivery_days_max} />
      </td>
      <td className="num">
        <Score value={o.score_adjusted} />
      </td>
      <td className="num">
        <Score value={o.confidence} />
      </td>
      <td className="num">
        <Percent value={o.coverage} digits={0} />
      </td>
      <td>
        <StatusBadge status={o.status} />
        {o.missing_count > 0 && <span className="mt-1 block text-xs faint">{o.missing_count} dado(s) pendente(s)</span>}
      </td>
      <td className="whitespace-nowrap text-xs" title={fmtDateTime(o.created_at)}>
        {fmtRelative(o.created_at)}
      </td>
    </tr>
  );
}

function Filters({ current, onApply }: { current: Record<string, string>; onApply: (f: Record<string, string | null>) => void }) {
  const markets = useApi<{ items: MarketRow[] }>("/markets");
  const cats = useApi<{ items: { category: string; products: number }[] }>("/categories");
  const sups = useApi<{ items: SupplierRow[] }>("/suppliers");
  const [f, setF] = useState<Record<string, string>>(current);
  const [err, setErr] = useState<string | null>(null);
  const statuses = useMemo(() => new Set((f.status || "").split(",").filter(Boolean)), [f.status]);

  useEffect(() => setF(current), [current]);

  const set = (k: string, v: string) => setF((p) => ({ ...p, [k]: v }));
  function toggleStatus(s: string) {
    const n = new Set(statuses);
    if (n.has(s)) n.delete(s);
    else n.add(s);
    set("status", OPP_STATUS_ORDER.filter((x) => n.has(x)).join(","));
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    const out: Record<string, string | null> = {};
    for (const k of FILTER_KEYS) out[k] = f[k]?.trim() ? f[k].trim() : null;
    for (const k of ["min_margin", "max_cost_usd"]) {
      if (out[k]) {
        const n = normalizeDecimalInput(out[k] as string);
        if (n === null) {
          setErr(`Valor inválido em ${k === "min_margin" ? "margem mínima" : "custo máximo"}.`);
          return;
        }
        out[k] = n;
      }
    }
    if (out.max_delivery && !/^\d+$/.test(out.max_delivery)) {
      setErr("Prazo máximo deve ser um número inteiro de dias.");
      return;
    }
    setErr(null);
    onApply(out);
  }

  return (
    <form onSubmit={submit} className="card" aria-label="Filtros" role="search">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Field id="f-q" label="Busca (nome do produto)">
          <input id="f-q" className="input" type="search" value={f.q || ""} onChange={(e) => set("q", e.target.value)} maxLength={100} />
        </Field>
        <Field id="f-market" label="País">
          <select id="f-market" className="select" value={f.market || ""} onChange={(e) => set("market", e.target.value)}>
            <option value="">Todos</option>
            {(markets.data?.items || []).map((m) => (
              <option key={m.code} value={m.code}>
                {m.code} — {m.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id="f-category" label="Categoria">
          <select id="f-category" className="select" value={f.category || ""} onChange={(e) => set("category", e.target.value)}>
            <option value="">Todas</option>
            {(cats.data?.items || []).map((c) => (
              <option key={c.category} value={c.category}>
                {c.category} ({c.products})
              </option>
            ))}
          </select>
        </Field>
        <Field id="f-supplier" label="Fornecedor (origem)">
          <select id="f-supplier" className="select" value={f.supplier || ""} onChange={(e) => set("supplier", e.target.value)}>
            <option value="">Todos</option>
            {(sups.data?.items || []).map((s) => (
              <option key={s.id} value={s.name}>
                {s.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id="f-min-margin" label="Margem mínima (fração)" help="0,25 = 25% (margem pré-ads)">
          <input id="f-min-margin" className="input" inputMode="decimal" value={f.min_margin || ""} onChange={(e) => set("min_margin", e.target.value)} aria-describedby="f-min-margin-help" />
        </Field>
        <Field id="f-max-delivery" label="Prazo máximo (dias)">
          <input id="f-max-delivery" className="input" inputMode="numeric" value={f.max_delivery || ""} onChange={(e) => set("max_delivery", e.target.value)} />
        </Field>
        <Field id="f-max-cost" label="Custo total máximo (USD)" help="Orçamento por unidade: produto + frete">
          <input id="f-max-cost" className="input" inputMode="decimal" value={f.max_cost_usd || ""} onChange={(e) => set("max_cost_usd", e.target.value)} aria-describedby="f-max-cost-help" />
        </Field>
        <fieldset className="sm:col-span-2 lg:col-span-1">
          <legend className="label">Estado</legend>
          <div className="flex flex-wrap gap-x-3 gap-y-1">
            {OPP_STATUS_ORDER.map((s) => (
              <label key={s} className="inline-flex items-center gap-1 text-sm">
                <input type="checkbox" checked={statuses.has(s)} onChange={() => toggleStatus(s)} />
                {OPP_STATUS[s].label}
              </label>
            ))}
          </div>
        </fieldset>
      </div>
      {err && (
        <p role="alert" className="mt-2 text-sm text-bad">
          {err}
        </p>
      )}
      <div className="mt-3 flex gap-2">
        <button type="submit" className="btn btn-primary">
          Aplicar filtros
        </button>
        <button
          type="button"
          className="btn"
          onClick={() => {
            setF({});
            onApply(Object.fromEntries(FILTER_KEYS.map((k) => [k, null])));
          }}
        >
          Limpar
        </button>
      </div>
    </form>
  );
}
