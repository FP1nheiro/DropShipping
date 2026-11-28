import { fmtDate, fmtNumber, toDisplayNumber } from "@/lib/format";

export interface Point {
  x: string; // data ISO ou rótulo
  y: string | number | null;
  note?: string;
}

/**
 * Gráfico de linha em SVG puro. Apenas desenha pontos recebidos da API;
 * acompanha tabela visualmente oculta (alternativa acessível).
 */
export function LineChart({
  points,
  title,
  yLabel,
  height = 160,
  yMin,
  yMax,
  formatY = (n: number) => fmtNumber(n, 2),
  showTable = false,
}: {
  points: Point[];
  title: string;
  yLabel: string;
  height?: number;
  yMin?: number;
  yMax?: number;
  formatY?: (n: number) => string;
  showTable?: boolean;
}) {
  const pts = points
    .map((p) => ({ ...p, n: toDisplayNumber(p.y) }))
    .filter((p): p is Point & { n: number } => p.n !== null);
  const width = 560;
  const pad = { l: 44, r: 12, t: 12, b: 26 };
  const innerW = width - pad.l - pad.r;
  const innerH = height - pad.t - pad.b;
  const ys = pts.map((p) => p.n);
  let lo = yMin ?? Math.min(...ys);
  let hi = yMax ?? Math.max(...ys);
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) {
    lo = 0;
    hi = 1;
  }
  if (hi === lo) {
    hi = hi + (Math.abs(hi) || 1) * 0.1;
    lo = lo - (Math.abs(lo) || 1) * 0.1;
  }
  const sx = (i: number) => pad.l + (pts.length <= 1 ? innerW / 2 : (i / (pts.length - 1)) * innerW);
  const sy = (v: number) => pad.t + innerH - ((v - lo) / (hi - lo)) * innerH;
  const d = pts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(p.n).toFixed(1)}`).join(" ");
  const ticks = [lo, (lo + hi) / 2, hi];
  const label = (x: string) => (/^\d{4}-\d{2}-\d{2}/.test(x) ? fmtDate(x.slice(0, 10)) : x);

  return (
    <figure className="m-0">
      <figcaption className="mb-1 text-xs muted">{title}</figcaption>
      {pts.length === 0 ? (
        <p className="text-sm faint">sem dados para o gráfico</p>
      ) : (
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-auto w-full max-w-[640px]"
          role="img"
          aria-label={`${title}: ${pts.length} ponto(s), de ${label(pts[0].x)} a ${label(pts[pts.length - 1].x)}`}
        >
          {ticks.map((t, i) => (
            <g key={i}>
              <line x1={pad.l} x2={width - pad.r} y1={sy(t)} y2={sy(t)} stroke="#2c333e" strokeDasharray="3 3" />
              <text x={pad.l - 6} y={sy(t) + 4} textAnchor="end" fontSize="10" fill="#a3adbb">
                {formatY(t)}
              </text>
            </g>
          ))}
          <text x={pad.l} y={height - 6} fontSize="10" fill="#a3adbb">
            {label(pts[0].x)}
          </text>
          {pts.length > 1 && (
            <text x={width - pad.r} y={height - 6} fontSize="10" fill="#a3adbb" textAnchor="end">
              {label(pts[pts.length - 1].x)}
            </text>
          )}
          {pts.length > 1 && <path d={d} fill="none" stroke="#4c8dff" strokeWidth="2" />}
          {pts.map((p, i) => (
            <circle key={i} cx={sx(i)} cy={sy(p.n)} r={pts.length > 30 ? 1.5 : 3} fill="#4c8dff">
              <title>{`${label(p.x)}: ${formatY(p.n)}${p.note ? ` (${p.note})` : ""}`}</title>
            </circle>
          ))}
        </svg>
      )}
      <div className={showTable ? "table-wrap mt-2" : "sr-only"}>
      <table className="data">
        <caption>{title} — dados do gráfico</caption>
        <thead>
          <tr>
            <th scope="col">Data</th>
            <th scope="col" className="num">
              {yLabel}
            </th>
          </tr>
        </thead>
        <tbody>
          {points.map((p, i) => (
            <tr key={i}>
              <th scope="row">{label(p.x)}</th>
              <td className="num">
                {toDisplayNumber(p.y) === null ? "—" : formatY(toDisplayNumber(p.y) as number)}
                {p.note ? ` (${p.note})` : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </figure>
  );
}

/** Barras horizontais com valor textual (não depende de cor). */
export function BarList({ items, title }: { items: { label: string; value: number }[]; title: string }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <figure className="m-0">
      <figcaption className="sr-only">{title}</figcaption>
      <ul className="space-y-2">
        {items.map((it) => (
          <li key={it.label} className="grid grid-cols-[minmax(120px,40%)_1fr_auto] items-center gap-3 text-sm">
            <span>{it.label}</span>
            <span className="h-2 rounded bg-surface-3" aria-hidden="true">
              <span className="block h-2 rounded bg-accent" style={{ width: `${(it.value / max) * 100}%` }} />
            </span>
            <span className="num w-10">{it.value}</span>
          </li>
        ))}
      </ul>
    </figure>
  );
}

/** Mini barra 0–100 com texto. */
export function Meter({ value, label }: { value: number | null; label: string }) {
  if (value === null) return <span className="faint">—</span>;
  const v = Math.max(0, Math.min(100, value));
  return (
    <span className="inline-flex items-center gap-2">
      <span className="tabular w-10 text-right">{fmtNumber(value, 1, 1)}</span>
      <span className="h-1.5 w-16 rounded bg-surface-3" aria-hidden="true" title={label}>
        <span className="block h-1.5 rounded bg-accent" style={{ width: `${v}%` }} />
      </span>
    </span>
  );
}
