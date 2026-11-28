"use client";

import type { ReactNode } from "react";

export function TableWrap({ children, label }: { children: ReactNode; label?: string }) {
  return (
    <div className="table-wrap" role={label ? "region" : undefined} aria-label={label} tabIndex={label ? 0 : undefined}>
      {children}
    </div>
  );
}

/** Cabeçalho ordenável: aria-sort + botão acessível. */
export function SortHeader({
  label,
  field,
  sort,
  order,
  onSort,
  numeric = false,
}: {
  label: string;
  field: string;
  sort: string;
  order: "asc" | "desc";
  onSort: (field: string) => void;
  numeric?: boolean;
}) {
  const active = sort === field;
  return (
    <th scope="col" className={numeric ? "num" : undefined} aria-sort={active ? (order === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" className="sort-btn" onClick={() => onSort(field)} title={`Ordenar por ${label}`}>
        {label}
        <span aria-hidden="true">{active ? (order === "asc" ? "▲" : "▼") : "↕"}</span>
      </button>
    </th>
  );
}

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (p: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  return (
    <nav aria-label="Paginação" className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
      <span className="muted tabular" aria-live="polite">
        {from}–{to} de {total}
      </span>
      <span className="flex items-center gap-2">
        <button type="button" className="btn btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          ← Anterior
        </button>
        <span className="tabular muted">
          Página {page} de {pages}
        </span>
        <button type="button" className="btn btn-sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Próxima →
        </button>
      </span>
    </nav>
  );
}
