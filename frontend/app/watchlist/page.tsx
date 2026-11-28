"use client";

import Link from "next/link";
import { useState } from "react";
import type { ApiError, WatchItem } from "@/lib/api";
import { api } from "@/lib/api";
import { useApi, toApiError } from "@/lib/useApi";
import { fmtDateTime, fmtMoney, fmtScore } from "@/lib/format";
import { OPP_STATUS, WATCH_EVENT, labelOf } from "@/lib/labels";
import { PageHeader } from "@/components/Layout";
import { Loading, ErrorView, Empty, ActionMessage } from "@/components/StateViews";
import { Badge } from "@/components/Badge";

export default function WatchlistPage() {
  const { data, error, loading, reload } = useApi<{ items: WatchItem[] }>("/watchlist");
  return (
    <>
      <PageHeader
        title="Watchlist"
        subtitle="Produtos monitorados com as mesmas coletas das execuções. Eventos são gerados ao comparar com a execução anterior."
      />
      {loading ? (
        <Loading lines={6} />
      ) : error ? (
        <ErrorView error={error} onRetry={reload} />
      ) : !data || data.items.length === 0 ? (
        <Empty hint={<>Abra um produto em <Link href="/products">Winning Products</Link> e use “Adicionar à watchlist”.</>}>
          Nenhum produto na watchlist.
        </Empty>
      ) : (
        <ul className="space-y-3" data-testid="watchlist">
          {data.items.map((w) => (
            <WatchCard key={w.id} w={w} onChanged={reload} />
          ))}
        </ul>
      )}
    </>
  );
}

function describe(kind: string, payload: Record<string, unknown>): string {
  const from = payload.from as string | undefined;
  const to = payload.to as string | undefined;
  if (kind === "status_change") return `${labelOf(OPP_STATUS, from)} → ${labelOf(OPP_STATUS, to)}`;
  if (kind === "score_change") return `${fmtScore(from)} → ${fmtScore(to)}`;
  if (kind === "price_change") return `${fmtMoney(from, "USD")} → ${fmtMoney(to, "USD")} (custo total)`;
  return Object.entries(payload)
    .map(([k, v]) => `${k}: ${String(v)}`)
    .join(" · ");
}

function WatchCard({ w, onChanged }: { w: WatchItem; onChanged: () => void }) {
  const [note, setNote] = useState(w.note ?? "");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok?: string; err?: ApiError } | null>(null);
  const noteId = `note-${w.id}`;

  async function save() {
    setBusy(true);
    setMsg(null);
    try {
      await api.patch(`/watchlist/${w.id}`, { note: note.trim() || null });
      setMsg({ ok: "Anotação salva." });
    } catch (e) {
      setMsg({ err: toApiError(e) });
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    setBusy(true);
    setMsg(null);
    try {
      await api.del(`/watchlist/${w.id}`);
      onChanged();
    } catch (e) {
      setMsg({ err: toApiError(e) });
      setBusy(false);
    }
  }

  return (
    <li className="card" data-testid="watch-item">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold">
            <Link href={`/products/${w.product_id}${w.market !== "*" ? `?market=${w.market}` : ""}`}>{w.product ?? `Produto #${w.product_id}`}</Link>
          </h2>
          <p className="text-xs muted">
            Mercado: {w.market === "*" ? "todos" : w.market} · adicionado em {fmtDateTime(w.created_at)}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {!confirming ? (
            <button type="button" className="btn btn-sm btn-danger" onClick={() => setConfirming(true)} disabled={busy}>
              Remover
            </button>
          ) : (
            <div role="alertdialog" aria-label="Confirmar remoção" className="flex flex-wrap items-center gap-2 rounded-md border border-line-strong bg-surface-2 px-2 py-1 text-sm">
              <span>Remover da watchlist?</span>
              <button type="button" className="btn btn-sm btn-danger" onClick={remove} disabled={busy} autoFocus>
                Confirmar remoção
              </button>
              <button type="button" className="btn btn-sm" onClick={() => setConfirming(false)} disabled={busy}>
                Cancelar
              </button>
            </div>
          )}
        </div>
      </div>
      <div className="mt-3 grid gap-2 md:grid-cols-[1fr_auto] md:items-end">
        <div>
          <label htmlFor={noteId} className="label">
            Anotação
          </label>
          <textarea id={noteId} className="textarea" maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
        <button type="button" className="btn" onClick={save} disabled={busy}>
          Salvar anotação
        </button>
      </div>
      {msg?.ok && (
        <div className="mt-2">
          <ActionMessage kind="ok">{msg.ok}</ActionMessage>
        </div>
      )}
      {msg?.err && (
        <div className="mt-2">
          <ErrorView error={msg.err} title="Falha" />
        </div>
      )}
      <h3 className="mt-4 mb-2 text-sm font-semibold">Eventos</h3>
      {w.events.length === 0 ? (
        <p className="text-sm faint">Sem eventos ainda (aparecem após uma nova execução que altere preço, estoque, score ou estado).</p>
      ) : (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">Quando</th>
                <th scope="col">Tipo</th>
                <th scope="col">Mercado</th>
                <th scope="col">Mudança</th>
                <th scope="col">Execução</th>
              </tr>
            </thead>
            <tbody>
              {w.events.map((e) => (
                <tr key={e.id}>
                  <th scope="row" className="whitespace-nowrap">
                    {fmtDateTime(e.created_at)}
                  </th>
                  <td>
                    <Badge tone="info">{labelOf(WATCH_EVENT, e.kind)}</Badge>
                  </td>
                  <td>{String(e.payload.market ?? "—")}</td>
                  <td>{describe(e.kind, e.payload)}</td>
                  <td>{e.run_id ? <Link href={`/runs/${e.run_id}`}>#{e.run_id}</Link> : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </li>
  );
}
