/**
 * Formatação pt-BR, null-safe. Valores monetários/decimais chegam da API como STRING;
 * aqui só convertemos para exibição (Intl). Nunca usar estes helpers para aritmética.
 */

export const LOCALE = "pt-BR";
export const TZ = "America/Recife";
export const DASH = "—";

export type Numeric = string | number | null | undefined;

/** Converte string/number da API em number apenas para exibição; null se ausente/inválido. */
export function toDisplayNumber(x: Numeric): number | null {
  if (x === null || x === undefined) return null;
  if (typeof x === "number") return Number.isFinite(x) ? x : null;
  const s = x.trim();
  if (s === "") return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

export function isMissing(x: unknown): boolean {
  if (x === null || x === undefined) return true;
  if (typeof x === "string" && x.trim() === "") return true;
  return false;
}

export function fmtNumber(x: Numeric, maxDigits = 2, minDigits = 0): string {
  const n = toDisplayNumber(x);
  if (n === null) return DASH;
  return new Intl.NumberFormat(LOCALE, {
    minimumFractionDigits: minDigits,
    maximumFractionDigits: Math.max(minDigits, maxDigits),
  }).format(n);
}

export function fmtInt(x: Numeric): string {
  return fmtNumber(x, 0, 0);
}

const CURRENCY_RE = /^[A-Z]{3}$/;

/**
 * Moeda: BRL com símbolo (R$ 1.234,56); demais com código ISO (USD 27,99),
 * para que a moeda original fique sempre explícita.
 */
export function fmtMoney(x: Numeric, currency: string | null | undefined, digits = 2): string {
  const n = toDisplayNumber(x);
  if (n === null) return DASH;
  const cur = (currency || "").toUpperCase();
  if (!CURRENCY_RE.test(cur)) {
    return `${fmtNumber(n, digits, digits)}${cur ? " " + cur : ""}`;
  }
  try {
    return new Intl.NumberFormat(LOCALE, {
      style: "currency",
      currency: cur,
      currencyDisplay: cur === "BRL" ? "symbol" : "code",
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }).format(n);
  } catch {
    return `${fmtNumber(n, digits, digits)} ${cur}`;
  }
}

/** Fração (0.25) → "25,0%". */
export function fmtPercent(fraction: Numeric, digits = 1): string {
  const n = toDisplayNumber(fraction);
  if (n === null) return DASH;
  return new Intl.NumberFormat(LOCALE, {
    style: "percent",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(n);
}

/** Pontuação 0–100 → "79,3". */
export function fmtScore(x: Numeric, digits = 1): string {
  return fmtNumber(x, digits, digits);
}

const DATE_ONLY = /^(\d{4})-(\d{2})-(\d{2})$/;

/** Interpreta ISO da API. Datas puras (AAAA-MM-DD) não sofrem conversão de fuso. */
export function parseApiDate(x: string | null | undefined): Date | null {
  if (!x) return null;
  const d = new Date(x);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function fmtDate(x: string | null | undefined): string {
  if (!x) return DASH;
  const m = DATE_ONLY.exec(x);
  if (m) return `${m[3]}/${m[2]}/${m[1]}`;
  const d = parseApiDate(x);
  if (!d) return DASH;
  return new Intl.DateTimeFormat(LOCALE, { timeZone: TZ, day: "2-digit", month: "2-digit", year: "numeric" }).format(d);
}

export function fmtDateTime(x: string | null | undefined): string {
  if (!x) return DASH;
  if (DATE_ONLY.test(x)) return fmtDate(x);
  const d = parseApiDate(x);
  if (!d) return DASH;
  return new Intl.DateTimeFormat(LOCALE, {
    timeZone: TZ,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

/** "há 3 h", "há 2 dias" (relativo a `now`). */
export function fmtRelative(x: string | null | undefined, now: Date = new Date()): string {
  const d = parseApiDate(x ?? null);
  if (!d) return DASH;
  const diffSec = Math.round((d.getTime() - now.getTime()) / 1000);
  const abs = Math.abs(diffSec);
  const rtf = new Intl.RelativeTimeFormat(LOCALE, { numeric: "auto" });
  if (abs < 60) return rtf.format(diffSec, "second");
  if (abs < 3600) return rtf.format(Math.round(diffSec / 60), "minute");
  if (abs < 86400) return rtf.format(Math.round(diffSec / 3600), "hour");
  return rtf.format(Math.round(diffSec / 86400), "day");
}

/** Aceita "1,5" ou "1.5" digitado pelo operador; devolve string decimal com ponto ou null se inválido. */
export function normalizeDecimalInput(raw: string): string | null {
  const s = raw.trim().replace(/\s/g, "");
  if (s === "") return null;
  let t = s;
  if (t.includes(",") && t.includes(".")) t = t.replace(/\./g, "").replace(",", ".");
  else t = t.replace(",", ".");
  return /^-?\d+(\.\d+)?$/.test(t) ? t : null;
}

export function fmtList(xs: (string | null | undefined)[] | null | undefined): string {
  const v = (xs || []).filter((x): x is string => !!x);
  return v.length ? v.join(", ") : DASH;
}
