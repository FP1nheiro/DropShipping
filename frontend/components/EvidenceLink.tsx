"use client";

import { useEffect, useId, useRef, useState } from "react";
import type { Evidence } from "@/lib/api";
import { api, evidenceApiUrl } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/format";
import { EvidenceTypeBadge } from "./Badge";
import { toApiError } from "@/lib/useApi";

export function ExternalLink({ href, children }: { href: string | null | undefined; children?: React.ReactNode }) {
  if (!href) return <span className="faint">—</span>;
  let safe = false;
  try {
    const u = new URL(href);
    safe = u.protocol === "https:" || u.protocol === "http:";
  } catch {
    safe = false;
  }
  if (!safe) return <span className="faint">{href}</span>;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children ?? href}
      <span className="sr-only"> (abre em nova aba)</span>
      <span aria-hidden="true"> ↗</span>
    </a>
  );
}

export function EvidenceDetails({ ev }: { ev: Evidence }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
      <dt className="muted">Evidência</dt>
      <dd>#{ev.id}</dd>
      <dt className="muted">Provedor</dt>
      <dd>{ev.provider}</dd>
      <dt className="muted">Tipo</dt>
      <dd>
        <EvidenceTypeBadge type={ev.evidence_type} />
      </dd>
      <dt className="muted">Coletado</dt>
      <dd>{fmtDateTime(ev.collected_at)}</dd>
      {ev.observed_at && (
        <>
          <dt className="muted">Observado</dt>
          <dd>{fmtDateTime(ev.observed_at)}</dd>
        </>
      )}
      {(ev.period_start || ev.period_end) && (
        <>
          <dt className="muted">Período</dt>
          <dd>
            {fmtDate(ev.period_start)} – {fmtDate(ev.period_end)}
          </dd>
        </>
      )}
      {ev.geo && (
        <>
          <dt className="muted">Geo</dt>
          <dd>{ev.geo}</dd>
        </>
      )}
      <dt className="muted">Expira</dt>
      <dd>{fmtDateTime(ev.expires_at)}</dd>
      <dt className="muted">Estado</dt>
      <dd>{ev.status}</dd>
      <dt className="muted">Fonte</dt>
      <dd className="break-all">
        <ExternalLink href={ev.source_url} />
      </dd>
      {ev.source_ref && (
        <>
          <dt className="muted">Ref.</dt>
          <dd className="break-all">{ev.source_ref}</dd>
        </>
      )}
      {ev.notes && (
        <>
          <dt className="muted">Notas</dt>
          <dd>{ev.notes}</dd>
        </>
      )}
    </dl>
  );
}

/** Link de proveniência: abre painel com dados da evidência (GET /evidence/{id}). */
export function EvidenceLink({ id, preloaded }: { id: number | null | undefined; preloaded?: Evidence }) {
  const [open, setOpen] = useState(false);
  const [ev, setEv] = useState<Evidence | null>(preloaded ?? null);
  const [err, setErr] = useState<string | null>(null);
  const panelId = useId();
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!open || ev || id == null) return;
    let alive = true;
    api
      .get<Evidence>(`/evidence/${id}`)
      .then((d) => alive && setEv(d))
      .catch((e) => alive && setErr(`${toApiError(e).message}${toApiError(e).requestId ? ` (request_id ${toApiError(e).requestId})` : ""}`));
    return () => {
      alive = false;
    };
  }, [open, ev, id]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onClick);
    };
  }, [open]);

  if (id == null) return <span className="faint">—</span>;
  return (
    <span ref={ref} className="relative inline-block">
      <button
        type="button"
        className="text-info underline decoration-dotted underline-offset-2 text-xs tabular"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((o) => !o)}
        title="Ver proveniência"
      >
        ev#{id}
      </button>
      {open && (
        <span
          id={panelId}
          role="dialog"
          aria-label={`Proveniência da evidência ${id}`}
          className="absolute left-0 z-30 mt-1 block w-72 rounded-md border border-line-strong bg-surface-2 p-3 text-left shadow-lg"
        >
          {ev ? <EvidenceDetails ev={ev} /> : err ? <span className="text-bad text-xs">{err}</span> : <span className="text-xs muted">Carregando…</span>}
          <span className="mt-2 block text-xs">
            <a href={evidenceApiUrl(id)} target="_blank" rel="noopener noreferrer">
              JSON da evidência<span className="sr-only"> (abre em nova aba)</span>
            </a>
          </span>
        </span>
      )}
    </span>
  );
}

export function EvidenceLinks({ ids }: { ids: number[] | null | undefined }) {
  if (!ids || ids.length === 0) return <span className="faint">sem evidência</span>;
  return (
    <span className="inline-flex flex-wrap gap-x-2 gap-y-1">
      {ids.map((i) => (
        <EvidenceLink key={i} id={i} />
      ))}
    </span>
  );
}
