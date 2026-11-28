import { DASH, fmtInt, fmtMoney, fmtNumber, fmtPercent, fmtScore, isMissing } from "@/lib/format";
import type { Numeric } from "@/lib/format";

function Missing() {
  return (
    <span className="faint" title="sem dados">
      {DASH}
      <span className="sr-only"> sem dados</span>
    </span>
  );
}

/** Valor monetário na moeda original (string da API). */
export function Money({ value, currency, digits = 2 }: { value: Numeric; currency: string | null | undefined; digits?: number }) {
  if (isMissing(value)) return <Missing />;
  return <span className="tabular">{fmtMoney(value, currency, digits)}</span>;
}

/** Fração → percentual. */
export function Percent({ value, digits = 1 }: { value: Numeric; digits?: number }) {
  if (isMissing(value)) return <Missing />;
  return <span className="tabular">{fmtPercent(value, digits)}</span>;
}

export function Num({ value, digits = 2, suffix }: { value: Numeric; digits?: number; suffix?: string }) {
  if (isMissing(value)) return <Missing />;
  return (
    <span className="tabular">
      {fmtNumber(value, digits)}
      {suffix ? ` ${suffix}` : ""}
    </span>
  );
}

export function Int({ value, suffix }: { value: Numeric; suffix?: string }) {
  if (isMissing(value)) return <Missing />;
  return (
    <span className="tabular">
      {fmtInt(value)}
      {suffix ? ` ${suffix}` : ""}
    </span>
  );
}

export function Score({ value }: { value: Numeric }) {
  if (isMissing(value)) return <Missing />;
  return <span className="tabular">{fmtScore(value)}</span>;
}

export { Missing };
