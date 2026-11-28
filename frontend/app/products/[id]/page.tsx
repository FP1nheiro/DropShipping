"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import type { ApiError, OpportunityDetail, ProductDetail, WatchItem } from "@/lib/api";
import { api } from "@/lib/api";
import { useApi, toApiError } from "@/lib/useApi";
import { PageHeader } from "@/components/Layout";
import { Loading, ErrorView, ActionMessage } from "@/components/StateViews";
import { StatusBadge } from "@/components/Badge";
import { fmtScore } from "@/lib/format";
import { OpportunityPanel } from "./OpportunityPanel";
import { ProductData } from "./ProductData";

export default function ProductDetailPage() {
  return (
    <Suspense fallback={<Loading lines={10} />}>
      <Inner />
    </Suspense>
  );
}

function Inner() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const sp = useSearchParams();
  const router = useRouter();
  const prod = useApi<ProductDetail>(id ? `/products/${encodeURIComponent(id)}` : null);

  const opps = useMemo(() => {
    const list = [...(prod.data?.opportunities || [])];
    list.sort((a, b) => Number(b.score_adjusted ?? -1) - Number(a.score_adjusted ?? -1));
    return list;
  }, [prod.data]);

  const wantOpp = sp.get("opp");
  const wantMarket = sp.get("market");
  const selected =
    opps.find((o) => String(o.id) === wantOpp) || opps.find((o) => o.market === wantMarket?.toUpperCase()) || opps[0] || null;

  const opp = useApi<OpportunityDetail>(selected ? `/opportunities/${selected.id}` : null);

  if (prod.loading) return <Loading lines={12} />;
  if (prod.error) return <ErrorView error={prod.error} onRetry={prod.reload} />;
  const p = prod.data;
  if (!p) return null;

  return (
    <>
      <p className="mb-2 text-sm">
        <Link href="/products">← Winning Products</Link>
      </p>
      <PageHeader
        title={p.name}
        subtitle={
          <>
            {p.category ?? "sem categoria"} · produto #{p.id}
            {p.gtin ? ` · GTIN ${p.gtin}` : ""}
            {p.run_id ? ` · oportunidades da execução #${p.run_id}` : ""}
          </>
        }
        actions={<WatchlistAction product={p} market={selected?.market ?? null} onChanged={prod.reload} />}
      />

      <div className="mb-4 flex flex-wrap items-end gap-3">
        {opps.length > 0 ? (
          <div>
            <label htmlFor="market-select" className="label">
              País / oportunidade
            </label>
            <select
              id="market-select"
              className="select min-w-[280px]"
              value={selected ? String(selected.id) : ""}
              onChange={(e) => {
                const o = opps.find((x) => String(x.id) === e.target.value);
                if (o) router.replace(`/products/${p.id}?market=${o.market}&opp=${o.id}`, { scroll: false });
              }}
            >
              {opps.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.market} · score {fmtScore(o.score_adjusted)} · {o.variant_sku ?? `listing ${o.listing_id}`}
                </option>
              ))}
            </select>
          </div>
        ) : (
          <p className="text-sm muted">Este produto não tem oportunidades avaliadas na última execução.</p>
        )}
        {selected && (
          <span className="pb-2">
            <StatusBadge status={selected.status} />
          </span>
        )}
      </div>

      <div className="grid gap-4">
        {selected &&
          (opp.loading ? (
            <Loading lines={8} />
          ) : opp.error ? (
            <ErrorView error={opp.error} onRetry={opp.reload} />
          ) : opp.data ? (
            <OpportunityPanel opp={opp.data} product={p} onReviewed={() => { void opp.reload(); void prod.reload(); }} />
          ) : null)}
        <ProductData p={p} market={selected?.market ?? null} />
      </div>
    </>
  );
}

function WatchlistAction({ product, market, onChanged }: { product: ProductDetail; market: string | null; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "ok" | "error"; text: string; err?: ApiError } | null>(null);
  async function add() {
    setBusy(true);
    setMsg(null);
    try {
      const w = await api.post<WatchItem>("/watchlist", { product_id: product.id, market: market ?? "*" });
      setMsg({ kind: "ok", text: `Adicionado à watchlist (${w.market === "*" ? "todos os mercados" : w.market}).` });
      onChanged();
    } catch (e) {
      const err = toApiError(e);
      setMsg({ kind: "error", text: err.message, err });
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex gap-2">
        {product.watchlist_item_id && (
          <Link href="/watchlist" className="btn">
            Na watchlist
          </Link>
        )}
        <button type="button" className="btn btn-primary" onClick={add} disabled={busy}>
          {busy ? "Adicionando…" : `Adicionar à watchlist${market ? ` (${market})` : ""}`}
        </button>
      </div>
      {msg && (
        <div className="max-w-md">
          {msg.kind === "ok" ? (
            <ActionMessage kind="ok">
              {msg.text} <Link href="/watchlist">Abrir watchlist</Link>
            </ActionMessage>
          ) : msg.err?.status === 409 ? (
            <ActionMessage kind="error">{msg.text}</ActionMessage>
          ) : (
            <ErrorView error={msg.err ?? null} title="Falha ao adicionar" />
          )}
        </div>
      )}
    </div>
  );
}
