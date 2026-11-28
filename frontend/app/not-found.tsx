import Link from "next/link";

export default function NotFound() {
  return (
    <div className="card">
      <h1 className="text-lg font-semibold">Página não encontrada</h1>
      <p className="mt-2 muted">
        <Link href="/">Voltar ao Dashboard</Link>
      </p>
    </div>
  );
}
