import type { ReactNode } from "react";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

export function Section({ title, children, actions, id }: { title: string; children: ReactNode; actions?: ReactNode; id?: string }) {
  const hid = id ? `${id}-h` : undefined;
  return (
    <section className="card" aria-labelledby={hid} id={id}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="section-title m-0" id={hid}>
          {title}
        </h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="rounded-md border border-line bg-surface-2 px-3 py-2">
      <dt className="text-xs muted">{label}</dt>
      <dd className="mt-0.5 text-lg font-semibold tabular">{value}</dd>
      {hint && <dd className="text-xs faint">{hint}</dd>}
    </div>
  );
}

export function Field({
  id,
  label,
  help,
  children,
  error,
}: {
  id: string;
  label: string;
  help?: ReactNode;
  children: ReactNode;
  error?: string | null;
}) {
  return (
    <div>
      <label htmlFor={id} className="label">
        {label}
      </label>
      {children}
      {help && (
        <p id={`${id}-help`} className="help">
          {help}
        </p>
      )}
      {error && (
        <p className="help" style={{ color: "var(--color-bad)" }} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
