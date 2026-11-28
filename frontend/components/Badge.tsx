import type { ReactNode } from "react";
import type { Tone } from "@/lib/labels";
import { EVIDENCE_TYPE, OPP_STATUS, PRICE_BASIS, PROVIDER_STATE, RUN_STATUS } from "@/lib/labels";

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span className={`badge tone-${tone}`} title={title}>
      {children}
    </span>
  );
}

function fromMap(map: Record<string, { label: string; tone: Tone }>, key: string | null | undefined, title?: string) {
  if (!key) return <span className="faint">—</span>;
  const v = map[key];
  return (
    <Badge tone={v?.tone ?? "neutral"} title={title ?? key}>
      {v?.label ?? key}
    </Badge>
  );
}

export const StatusBadge = ({ status }: { status: string | null | undefined }) => fromMap(OPP_STATUS, status);
export const RunStatusBadge = ({ status }: { status: string | null | undefined }) => fromMap(RUN_STATUS, status);
export const ProviderStateBadge = ({ state, title }: { state: string | null | undefined; title?: string }) =>
  fromMap(PROVIDER_STATE, state, title);
export const EvidenceTypeBadge = ({ type }: { type: string | null | undefined }) => fromMap(EVIDENCE_TYPE, type);
export const PriceBasisBadge = ({ basis }: { basis: string | null | undefined }) => fromMap(PRICE_BASIS, basis);

export function LiveValidatedBadge({ value }: { value: boolean }) {
  return value ? <Badge tone="ok">validada ao vivo</Badge> : <Badge tone="warn">NÃO validada ao vivo</Badge>;
}

export function BoolBadge({ value, yes = "sim", no = "não" }: { value: boolean | null | undefined; yes?: string; no?: string }) {
  if (value === null || value === undefined) return <span className="faint">—</span>;
  return <Badge tone={value ? "ok" : "neutral"}>{value ? yes : no}</Badge>;
}
