"use client";

import { useRef, useState } from "react";
import type { FormEvent } from "react";
import type { ApiError, ImportCommit, ImportPreview, ImportTemplate } from "@/lib/api";
import { api, templateCsvUrl } from "@/lib/api";
import { useApi, toApiError } from "@/lib/useApi";
import { Section, Field, Stat } from "@/components/Layout";
import { Loading, ErrorView, ActionMessage, Empty } from "@/components/StateViews";
import { Badge } from "@/components/Badge";

export function ImportWizard({ onImported }: { onImported: () => void }) {
  const tpl = useApi<{ items: ImportTemplate[] }>("/imports/templates");
  const [kind, setKind] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [ctxMarket, setCtxMarket] = useState("");
  const [ctxProduct, setCtxProduct] = useState("");
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [allowPartial, setAllowPartial] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const [done, setDone] = useState<ImportCommit | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const templates = tpl.data?.items || [];
  const current = templates.find((t) => t.kind === kind) || null;

  function reset() {
    setPreview(null);
    setDone(null);
    setErr(null);
    setAllowPartial(false);
  }

  function form(extra?: Record<string, string>): FormData {
    const fd = new FormData();
    fd.set("kind", kind);
    if (file) fd.set("file", file, file.name);
    const ctx: Record<string, string> = {};
    if (kind === "trends") {
      if (ctxMarket.trim()) ctx.market = ctxMarket.trim().toUpperCase();
      if (ctxProduct.trim()) ctx.product_name = ctxProduct.trim();
    }
    if (Object.keys(ctx).length) fd.set("context", JSON.stringify(ctx));
    for (const [k, v] of Object.entries(extra || {})) fd.set(k, v);
    return fd;
  }

  async function doPreview(e: FormEvent) {
    e.preventDefault();
    reset();
    if (!kind || !file) {
      setErr(toApiError(new Error("Escolha o tipo de importação e o arquivo CSV.")));
      return;
    }
    setBusy(true);
    try {
      setPreview(await api.postForm<ImportPreview>("/imports/preview", form()));
    } catch (e2) {
      setErr(toApiError(e2));
    } finally {
      setBusy(false);
    }
  }

  async function doCommit() {
    if (!preview) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await api.postForm<ImportCommit>("/imports/commit", form({ token: preview.token, allow_partial: allowPartial ? "true" : "false" }));
      setDone(r);
      onImported();
    } catch (e2) {
      setErr(toApiError(e2));
    } finally {
      setBusy(false);
    }
  }

  const previewCols = preview?.preview.length ? Object.keys(preview.preview[0]) : [];
  const canCommit = !!preview && preview.rows_valid > 0 && (preview.rows_invalid === 0 || allowPartial);

  return (
    <Section title="Importação CSV" id="import">
      {tpl.loading ? (
        <Loading lines={3} />
      ) : tpl.error ? (
        <ErrorView error={tpl.error} onRetry={tpl.reload} />
      ) : (
        <>
          <form onSubmit={doPreview} aria-label="Importar CSV" className="grid gap-3 md:grid-cols-[260px_1fr_auto] md:items-end">
            <Field id="imp-kind" label="1. Tipo de dados">
              <select
                id="imp-kind"
                className="select"
                value={kind}
                onChange={(e) => {
                  setKind(e.target.value);
                  reset();
                }}
              >
                <option value="">Selecione…</option>
                {templates.map((t) => (
                  <option key={t.kind} value={t.kind}>
                    {t.title} ({t.kind})
                  </option>
                ))}
              </select>
            </Field>
            <Field id="imp-file" label="2. Arquivo CSV (UTF-8)">
              <input
                id="imp-file"
                ref={fileRef}
                className="input"
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => {
                  setFile(e.target.files?.[0] ?? null);
                  reset();
                }}
              />
            </Field>
            <button type="submit" className="btn btn-primary" disabled={busy || !kind || !file}>
              {busy && !preview ? "Validando…" : "3. Pré-visualizar"}
            </button>
            {kind === "trends" && (
              <div className="grid gap-3 sm:grid-cols-2 md:col-span-3">
                <Field id="imp-ctx-market" label="Mercado (para multiTimeline.csv nativo)" help="ISO-2, ex.: US. Só necessário para o arquivo exportado do Google Trends.">
                  <input id="imp-ctx-market" className="input uppercase" maxLength={2} value={ctxMarket} onChange={(e) => { setCtxMarket(e.target.value); reset(); }} />
                </Field>
                <Field id="imp-ctx-product" label="Nome exato do produto (multiTimeline.csv)">
                  <input id="imp-ctx-product" className="input" maxLength={200} value={ctxProduct} onChange={(e) => { setCtxProduct(e.target.value); reset(); }} />
                </Field>
              </div>
            )}
          </form>

          {current && (
            <div className="mt-4 rounded-md border border-line p-3" data-testid="template-doc">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold">{current.title}</h3>
                  <p className="text-xs muted">{current.description}</p>
                </div>
                <a className="btn btn-sm" href={templateCsvUrl(current.kind)} download>
                  Baixar template {current.kind}.csv
                </a>
              </div>
              <div className="table-wrap">
                <table className="data">
                  <thead>
                    <tr>
                      <th scope="col">Coluna</th>
                      <th scope="col">Obrigatória</th>
                      <th scope="col">Tipo</th>
                      <th scope="col">Ajuda / valores</th>
                    </tr>
                  </thead>
                  <tbody>
                    {current.columns.map((c) => (
                      <tr key={c.name}>
                        <th scope="row">
                          <code>{c.name}</code>
                        </th>
                        <td>{c.required ? <Badge tone="warn">obrigatória</Badge> : <span className="faint">opcional</span>}</td>
                        <td>{c.type}</td>
                        <td className="text-xs">
                          {c.help}
                          {c.choices.length > 0 && <span className="block">valores: {c.choices.join(", ")}</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="mt-4 space-y-3" aria-live="polite">
            {err && <ErrorView error={err} title="Importação rejeitada" />}
            {preview && (
              <div data-testid="import-preview" className="space-y-3">
                <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <Stat label="Linhas" value={preview.rows_total} />
                  <Stat label="Válidas" value={<span data-testid="rows-valid">{preview.rows_valid}</span>} />
                  <Stat label="Inválidas" value={<span data-testid="rows-invalid">{preview.rows_invalid}</span>} />
                  <Stat label="Já importado?" value={preview.already_imported ? "sim (idempotente)" : "não"} />
                </dl>
                {preview.already_imported && <ActionMessage kind="info">Este arquivo já foi importado; confirmar não duplica dados.</ActionMessage>}
                {preview.errors.length > 0 && (
                  <div className="table-wrap">
                    <table className="data" data-testid="import-errors">
                      <caption>Erros por linha{preview.errors_truncated ? " (lista truncada)" : ""}</caption>
                      <thead>
                        <tr>
                          <th scope="col" className="num">Linha</th>
                          <th scope="col">Campo</th>
                          <th scope="col">Erro</th>
                        </tr>
                      </thead>
                      <tbody>
                        {preview.errors.map((x, i) => (
                          <tr key={i}>
                            <th scope="row" className="num">{x.row}</th>
                            <td><code>{x.field ?? "—"}</code></td>
                            <td>{x.message}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {preview.warnings.length > 0 && (
                  <div className="table-wrap">
                    <table className="data">
                      <caption>Avisos (não bloqueiam)</caption>
                      <thead>
                        <tr>
                          <th scope="col" className="num">Linha</th>
                          <th scope="col">Campo</th>
                          <th scope="col">Aviso</th>
                        </tr>
                      </thead>
                      <tbody>
                        {preview.warnings.map((x, i) => (
                          <tr key={i}>
                            <th scope="row" className="num">{x.row}</th>
                            <td><code>{x.field ?? "—"}</code></td>
                            <td>{x.message}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {preview.preview.length === 0 ? (
                  <Empty>Sem linhas para pré-visualizar.</Empty>
                ) : (
                  <div className="table-wrap max-h-[360px] overflow-auto">
                    <table className="data">
                      <caption>Pré-visualização (valores interpretados; vazio = inválido/ausente)</caption>
                      <thead>
                        <tr>
                          {previewCols.map((c) => (
                            <th key={c} scope="col">{c}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {preview.preview.map((row, i) => (
                          <tr key={i}>
                            {previewCols.map((c) => {
                              const v = row[c];
                              return <td key={c} className="text-xs">{v === null || v === undefined ? <span className="faint">—</span> : typeof v === "object" ? JSON.stringify(v) : String(v)}</td>;
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {preview.rows_invalid > 0 && preview.rows_valid > 0 && (
                  <div className="alert tone-warn">
                    <label className="inline-flex items-start gap-2 text-sm">
                      <input type="checkbox" checked={allowPartial} onChange={(e) => setAllowPartial(e.target.checked)} className="mt-1" />
                      <span>
                        Importar parcialmente: {preview.rows_invalid} linha(s) inválida(s) serão <strong>descartadas</strong> e apenas {preview.rows_valid} válida(s) entrarão na base. Prefira corrigir o arquivo.
                      </span>
                    </label>
                  </div>
                )}
                {preview.rows_valid === 0 && <ActionMessage kind="error">Nenhuma linha válida: corrija o arquivo e pré-visualize novamente.</ActionMessage>}
                <div className="flex gap-2">
                  <button type="button" className="btn btn-primary" disabled={!canCommit || busy} onClick={doCommit}>
                    {busy ? "Importando…" : "4. Confirmar importação"}
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => {
                      reset();
                      setFile(null);
                      if (fileRef.current) fileRef.current.value = "";
                    }}
                  >
                    Recomeçar
                  </button>
                </div>
              </div>
            )}
            {done && (
              <ActionMessage kind="ok">
                Importação {done.status === "already_imported" ? "já existente (nada duplicado)" : "concluída"}: lote #{done.batch_id}, {done.rows_imported} linha(s) importada(s).
              </ActionMessage>
            )}
          </div>
        </>
      )}
    </Section>
  );
}
