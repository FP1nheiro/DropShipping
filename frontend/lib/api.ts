/**
 * Cliente tipado da API local (FastAPI). Dinheiro/decimais = string (nunca float).
 * Erros: {"error": {code, message, details, request_id}} → ApiError.
 */

export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8000/api/v1").replace(/\/+$/, "");

export type Dec = string; // decimal serializado como string
export type ISODate = string;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly requestId: string | null;

  constructor(status: number, code: string, message: string, details: unknown = null, requestId: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

/** Interpreta o corpo de erro da API (ou qualquer corpo inesperado) num ApiError. */
export function parseApiError(status: number, bodyText: string, headerRequestId: string | null = null): ApiError {
  let body: unknown = null;
  try {
    body = bodyText ? JSON.parse(bodyText) : null;
  } catch {
    body = null;
  }
  if (body && typeof body === "object" && "error" in body) {
    const e = (body as { error: unknown }).error;
    if (e && typeof e === "object") {
      const o = e as Record<string, unknown>;
      return new ApiError(
        status,
        typeof o.code === "string" ? o.code : `http_${status}`,
        typeof o.message === "string" && o.message ? o.message : `Erro HTTP ${status}`,
        o.details ?? null,
        typeof o.request_id === "string" ? o.request_id : headerRequestId,
      );
    }
  }
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    return new ApiError(status, `http_${status}`, typeof d === "string" ? d : `Erro HTTP ${status}`, d, headerRequestId);
  }
  const snippet = bodyText ? bodyText.slice(0, 200) : "";
  return new ApiError(status, `http_${status}`, snippet ? `Erro HTTP ${status}: ${snippet}` : `Erro HTTP ${status}`, null, headerRequestId);
}

/** Lista "details" de validação em mensagens legíveis. */
export function errorDetailLines(details: unknown): string[] {
  if (!details) return [];
  if (typeof details === "string") return [details];
  if (Array.isArray(details)) {
    return details.map((d) => {
      if (typeof d === "string") return d;
      if (d && typeof d === "object") {
        const o = d as Record<string, unknown>;
        const loc = Array.isArray(o.loc) ? o.loc.filter((x) => x !== "body").join(".") : o.field ?? "";
        const row = o.row !== undefined ? `linha ${o.row}` : "";
        const where = [row, loc].filter(Boolean).join(" · ");
        const msg = (o.msg ?? o.message ?? JSON.stringify(o)) as string;
        return where ? `${where}: ${msg}` : String(msg);
      }
      return String(d);
    });
  }
  if (typeof details === "object") {
    return Object.entries(details as Record<string, unknown>).map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`);
  }
  return [String(details)];
}

type QueryValue = string | number | boolean | null | undefined | (string | number)[];

/** Monta query string ignorando vazios; arrays viram lista separada por vírgula. */
export function buildQuery(params: Record<string, QueryValue>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === "") continue;
    if (Array.isArray(v)) {
      const items = v.map(String).filter((x) => x !== "");
      if (items.length) sp.set(k, items.join(","));
      continue;
    }
    sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export function apiUrl(path: string): string {
  return `${API_BASE}${path.startsWith("/") ? path : "/" + path}`;
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  json?: unknown;
  form?: FormData;
  signal?: AbortSignal;
}

export async function apiFetch<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  let body: BodyInit | undefined;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  } else if (opts.form) {
    body = opts.form;
  }
  let res: Response;
  try {
    res = await fetch(apiUrl(path), {
      method: opts.method || "GET",
      headers,
      body,
      signal: opts.signal,
      credentials: "omit",
      cache: "no-store",
    });
  } catch (err) {
    if ((err as { name?: string })?.name === "AbortError") throw err;
    throw new ApiError(0, "network_error", `Não foi possível conectar à API local (${API_BASE}). O backend está rodando?`);
  }
  const text = await res.text();
  if (!res.ok) throw parseApiError(res.status, text, res.headers.get("X-Request-ID"));
  if (!text) return undefined as T;
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new ApiError(res.status, "invalid_json", "Resposta da API não é JSON válido", null, res.headers.get("X-Request-ID"));
  }
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => apiFetch<T>(path, { signal }),
  post: <T>(path: string, json?: unknown) => apiFetch<T>(path, { method: "POST", json: json ?? {} }),
  postForm: <T>(path: string, form: FormData) => apiFetch<T>(path, { method: "POST", form }),
  put: <T>(path: string, json: unknown) => apiFetch<T>(path, { method: "PUT", json }),
  patch: <T>(path: string, json: unknown) => apiFetch<T>(path, { method: "PATCH", json }),
  del: <T>(path: string) => apiFetch<T>(path, { method: "DELETE" }),
};

export const reportUrl = (runId: number, format: "markdown" | "csv") => apiUrl(`/reports/${runId}?format=${format}`);
export const templateCsvUrl = (kind: string) => apiUrl(`/imports/templates/${encodeURIComponent(kind)}.csv`);
export const evidenceApiUrl = (id: number) => apiUrl(`/evidence/${id}`);

// ------------------------------------------------------------------ tipos

export interface Paged<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

export interface Health {
  status: string;
  version: string;
  mode: "demo" | "real";
  env: string;
  timezone: string;
  paid_apis_allowed: boolean;
  ai_provider: string;
}

export interface Evidence {
  id: number;
  provider: string;
  source_url: string | null;
  source_ref: string | null;
  collected_at: ISODate | null;
  observed_at: ISODate | null;
  period_start: ISODate | null;
  period_end: ISODate | null;
  geo: string | null;
  units: string | null;
  evidence_type: string;
  status: string;
  notes: string | null;
  expires_at: ISODate | null;
  import_batch_id: number | null;
}

export interface Run {
  id: number;
  kind: string;
  trigger: string;
  status: string;
  params: Record<string, unknown> | null;
  current_stage: string | null;
  progress: Record<string, unknown> | null;
  counters: Record<string, number> | null;
  unavailable_sources: unknown[] | null;
  pending_tasks_count: number;
  error: string | null;
  cancel_requested: boolean;
  config_version: string | null;
  created_at: ISODate;
  started_at: ISODate | null;
  finished_at: ISODate | null;
  scheduled_for: ISODate | null;
}

export interface RunDetail extends Run {
  logs: { ts: ISODate; level: string; stage: string | null; message: string }[];
  usage: { provider: string; operation: string; calls: number; points: Dec | number | null; failures: number | null }[];
  pending_tasks: string[];
}

export interface ProviderHealth {
  name: string;
  state: string;
  message?: string;
  capabilities?: string[];
  live_validated: boolean;
  docs_verified_at?: string | null;
  docs_urls?: string[];
  quota?: Record<string, unknown> | null;
  fallback?: string | null;
  paid?: boolean;
}

export interface Dashboard {
  mode: "demo" | "real";
  latest_run: Run | null;
  active_run: Run | null;
  opportunities_by_status: Record<string, number>;
  totals: Record<string, number>;
  capital: { budget_brl: Dec; reserve_brl: Dec; available_brl: Dec };
  providers: { name: string; state: string; live_validated: boolean }[];
  alerts: { level: string; message: string }[];
}

export interface OpportunitySummary {
  id: number;
  run_id: number;
  product_id: number;
  variant_id: number;
  listing_id: number;
  market: string;
  status: string;
  status_reasons: string[];
  score_observed: Dec | null;
  coverage: Dec | null;
  confidence: Dec | null;
  score_adjusted: Dec | null;
  suggested_price: Dec | null;
  price_currency: string | null;
  price_basis: string | null;
  landed_cost_usd: Dec | null;
  contribution_pre_ads: Dec | null;
  margin_pre_ads: Dec | null;
  delivery_days_max: number | null;
  cash_upfront_brl: Dec | null;
  missing_count: number;
  created_at: ISODate;
  config_version: string | null;
  product?: { id: number; name: string; category: string | null; image_url: string | null; image_source: string | null };
  supplier?: { id: number; name: string; url: string | null; provider: string; origin_country: string | null };
  variant_sku?: string;
}

export interface Dimension {
  score: Dec | null;
  weight: Dec | null;
  quality: Dec | null;
  freshness: Dec | null;
  comparability: Dec | null;
  explanation: string | null;
  evidence_ids: number[];
  inputs?: Record<string, unknown>;
}

export interface ScenarioResult {
  calc_currency: string;
  values: Record<string, Dec | number | null>;
  flags: string[];
  missing: string[];
}

export interface OpportunityDetail extends OpportunitySummary {
  breakdown: {
    confidence?: Dec;
    coverage?: Dec;
    dimensions?: Record<string, Dimension>;
    score_adjusted?: Dec;
    score_observed?: Dec;
    version?: string;
    weights?: Record<string, Dec>;
  } | null;
  finance: {
    available_capital_brl?: Dec;
    capacity_alert?: string | null;
    capacity_orders?: number | null;
    demo?: boolean;
    essentials?: Record<string, string>;
    scenarios?: Record<string, ScenarioResult | string | null>;
  } | null;
  missing: string[] | null;
  evidence_ids: number[] | null;
  evidence: Evidence[];
  reviews: { id: number; decision: string; note: string | null; author: string; created_at: ISODate }[];
  regulatory_checklist: { item: string; source?: string | null; verified?: boolean }[];
}

export interface ShippingQuote {
  id: number;
  listing_id: number;
  origin_country: string | null;
  dest_country: string;
  postcode: string | null;
  method: string | null;
  quantity: number;
  cost: Dec | null;
  currency: string | null;
  days_min: number | null;
  days_max: number | null;
  processing_days: number | null;
  tracking: boolean | null;
  tax_status: string | null;
  taxes_fee: Dec | null;
  evidence_id: number | null;
  collected_at: ISODate | null;
  valid_until: ISODate | null;
}

export interface ProductDetail {
  id: number;
  name: string;
  category: string | null;
  description: string | null;
  image_url: string | null;
  image_source: string | null;
  gtin: string | null;
  status: string;
  keywords: { term: string; language: string | null }[];
  variants: { id: number; sku: string; name: string | null; attributes: Record<string, unknown> | null; weight_g: Dec | null }[];
  listings: {
    id: number; variant_id: number; variant_sku: string; supplier: string; provider: string; external_id: string | null;
    external_variant_id: string | null; url: string | null; price: Dec | null; currency: string | null;
    origin_country: string | null; price_evidence_id: number | null; updated_at: ISODate | null;
  }[];
  price_history: { listing_id: number; price: Dec; currency: string; collected_at: ISODate; evidence_id: number | null }[];
  inventory_history: { listing_id: number; country_code: string | null; quantity: number | null; collected_at: ISODate; evidence_id: number | null }[];
  shipping_quotes: ShippingQuote[];
  competitors: {
    id: number; market: string; url: string | null; seller: string | null; price: Dec | null; currency: string | null;
    shipping_price: Dec | null; bundle_qty: number | null; includes_tax: boolean | null; observed_at: ISODate | null; evidence_id: number | null;
  }[];
  ads: { id: number; platform: string; url: string | null; market: string | null; advertiser: string | null; first_seen: ISODate | null; last_seen: ISODate | null; status: string | null; evidence_id: number | null }[];
  signals: {
    id: number; market: string; term: string; metric: string; value: Dec | null; unit: string | null; source: string | null;
    methodology: string | null; period_start: ISODate | null; period_end: ISODate | null; extra: Record<string, unknown> | null; evidence_id: number | null;
  }[];
  trends: { key: string; points: { date: string; value: string; below_one: boolean }[] }[];
  opportunities: OpportunitySummary[];
  run_id: number | null;
  watchlist_item_id: number | null;
}

export interface MarketRow {
  code: string; name: string; languages: string[]; currency: string; region: string | null; enabled: boolean;
  representative_postcodes: string[];
  products_with_demand_signal: number; opportunities_evaluated: number; review_ready: number;
  median_margin_pre_ads: Dec | null; mean_confidence: Dec | null; competitor_offers: number;
  median_competitor_price: Dec | null; median_competitor_price_currency: string; competitor_offers_without_fx: number;
  shipping_quotes: number; median_shipping_usd: Dec | null; shipping_quotes_without_fx: number;
  collected_tax_rate: Dec | null; tax_source: string | null; regulatory_checked: number; regulatory_total: number;
}

export interface SupplierRow {
  id: number; name: string; provider: string; url: string | null; listings: number;
  origin_countries: string[]; stock_countries: string[]; last_quote_at: ISODate | null;
}

export interface SupplierListing {
  id: number; product_id: number; product: string; variant_sku: string; external_id: string | null;
  external_variant_id: string | null; url: string | null; price: Dec | null; currency: string | null;
  origin_country: string | null; stock: { quantity: number | null; country_code: string | null; collected_at: ISODate } | null;
  quotes: ShippingQuote[]; updated_at: ISODate | null;
}

export interface QuoteResponse {
  supported: boolean;
  dry_run?: boolean;
  message?: string;
  estimate: { provider: string; points_estimated: number; state: string; quota: Record<string, unknown> | null; live_validated: boolean } | null;
  quotes?: ShippingQuote[];
}

export interface WatchItem {
  id: number; product_id: number; product: string | null; market: string; note: string | null; created_at: ISODate;
  events: { id: number; kind: string; payload: Record<string, unknown>; run_id: number | null; created_at: ISODate }[];
}

export interface Assumption {
  market: string; key: string; value: Dec | null; unit: string | null; currency: string | null; evidence_type: string;
  source_url: string | null; verified_at: ISODate | null; notes: string | null; updated_at: ISODate | null;
}

export type AppConfig = Record<string, unknown> & {
  countries: string[];
  search_terms: string[];
  max_products_per_run: number;
  max_quoted_candidates: number;
};

export interface SettingsResponse {
  config: AppConfig;
  config_version: string;
  available_capital_brl: Dec;
  assumptions: Assumption[];
  environment: Record<string, string | number | boolean | null>;
  fx_rates: { base: string; quote: string; rate: Dec; rate_date: string; source: string }[];
}

export interface ImportTemplate {
  kind: string; title: string; description: string;
  columns: { name: string; required: boolean; type: string; choices: string[]; help: string }[];
}

export interface ImportPreview {
  kind: string; token: string; rows_total: number; rows_valid: number; rows_invalid: number;
  errors: { row: number; field: string | null; message: string }[]; errors_truncated: boolean;
  warnings: { row: number; field: string | null; message: string }[];
  preview: Record<string, unknown>[];
  already_imported: boolean;
}

export interface ImportCommit {
  batch_id: number; status: string; rows_imported: number; [k: string]: unknown;
}

export interface ScenarioCalcResponse {
  scenario: ScenarioResult;
  organic: ScenarioResult;
  fx_used: Record<string, { rate: Dec; date: string | null; source: string }>;
  note: string;
  capacity_orders?: number | null;
  upfront_per_order_brl?: Dec;
  cash_projection?: unknown;
}
