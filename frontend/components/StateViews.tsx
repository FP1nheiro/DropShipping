import type { ReactNode } from "react";
import type { ApiError } from "@/lib/api";
import { errorDetailLines } from "@/lib/api";

export function Loading({ lines = 4, label = "Carregando…" }: { lines?: number; label?: string }) {
  return (
    <div role="status" aria-live="polite" aria-busy="true" className="space-y-2 py-2">
      <span className="sr-only">{label}</span>
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} className="skeleton" style={{ width: `${90 - ((i * 13) % 35)}%`, height: 14 }} aria-hidden="true" />
      ))}
    </div>
  );
}

export function ErrorView({ error, onRetry, title = "Erro ao carregar" }: { error: ApiError | null; onRetry?: () => void; title?: string }) {
  if (!error) return null;
  const lines = errorDetailLines(error.details);
  return (
    <div role="alert" className="alert tone-bad" style={{ background: "#2a1517" }}>
      <p className="font-semibold">
        {title}: {error.message}
      </p>
      {lines.length > 0 && (
        <ul className="mt-1 list-disc pl-5 text-sm">
          {lines.slice(0, 20).map((l, i) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
      )}
      <p className="mt-1 text-xs" style={{ color: "#f5b8bc" }}>
        código: <code>{error.code}</code>
        {error.status ? ` · HTTP ${error.status}` : ""}
        {error.requestId ? (
          <>
            {" "}
            · request_id: <code>{error.requestId}</code>
          </>
        ) : null}
      </p>
      {onRetry && (
        <button type="button" className="btn btn-sm mt-2" onClick={onRetry}>
          Tentar novamente
        </button>
      )}
    </div>
  );
}

export function Empty({ children = "Sem dados.", hint }: { children?: ReactNode; hint?: ReactNode }) {
  return (
    <div className="rounded-md border border-dashed border-line px-4 py-5 text-sm muted" data-state="empty">
      <p className="font-medium text-fg">{children}</p>
      {hint && <p className="mt-1">{hint}</p>}
    </div>
  );
}

export function NoResults({ onClear }: { onClear?: () => void }) {
  return (
    <div className="rounded-md border border-dashed border-line px-4 py-5 text-sm muted" data-state="no-results">
      <p className="font-medium text-fg">Sem resultados para os filtros aplicados.</p>
      {onClear && (
        <button type="button" className="btn btn-sm mt-2" onClick={onClear}>
          Limpar filtros
        </button>
      )}
    </div>
  );
}

/** Mensagem de sucesso/erro de ação (POST/PUT). */
export function ActionMessage({ kind, children }: { kind: "ok" | "error" | "info"; children: ReactNode }) {
  const tone = kind === "ok" ? "tone-ok" : kind === "error" ? "tone-bad" : "tone-info";
  return (
    <div role={kind === "error" ? "alert" : "status"} className={`alert ${tone}`}>
      {children}
    </div>
  );
}
