"""CLI do Global Hunter AI: python -m app.cli <comando>."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from app.core.config import DATA_DIR, REPO_ROOT, Settings, get_settings
from app.core.logging import configure_logging
from app.db.migrate import upgrade
from app.db.session import session_scope


def _settings(demo: bool | None = None) -> Settings:
    s = get_settings()
    if demo is not None and demo != s.demo_mode:
        s = s.model_copy(update={"demo_mode": demo})
    return s


def cmd_db_upgrade(a: argparse.Namespace) -> int:
    s = _settings(a.demo)
    upgrade(s.active_db_path)
    print(f"Banco atualizado: {s.active_db_path}")
    return 0


def cmd_providers(a: argparse.Namespace) -> int:
    from app.services.registry import get_registry

    s = _settings(a.demo)
    upgrade(s.active_db_path)
    for h in get_registry(s).health():
        flag = "validada ao vivo" if h["live_validated"] else "não validada ao vivo"
        print(f"- {h['name']:<18} {h['state']:<20} ({flag}) {h['message']}")
        if h.get("fallback"):
            print(f"  fallback: {h['fallback']}")
    return 0


def cmd_research_run(a: argparse.Namespace) -> int:
    from app.jobs.pipeline import RunParams, create_run, execute_run, recover_abandoned_runs
    from app.services.app_config import load_config
    from app.services.registry import get_registry

    s = _settings(a.demo)
    upgrade(s.active_db_path)
    req = {"countries": a.countries.split(",") if a.countries else None, "max_products": a.max_products,
           "max_quoted": a.max_quoted, "discover": not a.no_discover}
    with session_scope(s.active_db_path) as db:
        recover_abandoned_runs(db)
        cfg = load_config(db)
        params = RunParams.from_request(cfg, {k: v for k, v in req.items() if v is not None})
        run = create_run(db, cfg, params, "cli")
        db.commit()
        rid = run.id
    print(f"Execução #{rid} iniciada ({'DEMO' if s.demo_mode else 'real'})…", flush=True)
    status = execute_run(rid, s, get_registry(s))
    print(f"Execução #{rid}: {status}")
    return cmd_research_status(argparse.Namespace(run_id=rid, demo=a.demo)) if status != "missing" else 1


def cmd_research_status(a: argparse.Namespace) -> int:
    from app.models import JobRun, Opportunity

    s = _settings(a.demo)
    with session_scope(s.active_db_path) as db:
        r = db.get(JobRun, a.run_id)
        if r is None:
            print("execução não encontrada", file=sys.stderr)
            return 1
        print(json.dumps({"id": r.id, "status": r.status, "stage": r.current_stage, "counters": r.counters,
                          "unavailable_sources": r.unavailable_sources, "error": r.error}, ensure_ascii=False, indent=2))
        by: dict[str, int] = {}
        for o in db.query(Opportunity).filter(Opportunity.run_id == r.id):
            by[o.status] = by.get(o.status, 0) + 1
        print("Oportunidades por status:", by or "nenhuma")
        if r.pending_tasks:
            print(f"Pendências ({len(r.pending_tasks)}): primeira: {r.pending_tasks[0]}")
    return 0


def cmd_research_cancel(a: argparse.Namespace) -> int:
    from app.models import JobRun

    s = _settings(a.demo)
    with session_scope(s.active_db_path) as db:
        r = db.get(JobRun, a.run_id)
        if r is None or r.status not in ("queued", "running"):
            print("execução não está ativa", file=sys.stderr)
            return 1
        r.cancel_requested = True
    print("cancelamento solicitado (cooperativo)")
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    from app.reports.builder import build_csv, build_markdown

    s = _settings(a.demo)
    with session_scope(s.active_db_path) as db:
        body = build_markdown(db, a.run_id, s.demo_mode, s.tz) if a.format == "markdown" else build_csv(db, a.run_id, s.demo_mode)
    ext = "md" if a.format == "markdown" else "csv"
    out = Path(a.out) if a.out else s.exports_dir / ("demo" if s.demo_mode else "real") / f"run-{a.run_id}.{ext}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding="utf-8-sig" if ext == "csv" else "utf-8")
    print(f"Relatório salvo em {out}")
    return 0


def _import_file(s: Settings, kind: str, path: Path, allow_partial: bool, context: dict | None, yes: bool,
                 raw: bytes | None = None) -> int:
    from app.services import imports
    from app.services.app_config import load_config

    raw = raw if raw is not None else path.read_bytes()
    with session_scope(s.active_db_path) as db:
        markets = imports.known_markets(db)
    parsed = imports.parse_csv(kind, raw, max_bytes=s.max_upload_bytes, context=context, markets=markets)
    summ = parsed.summary()
    print(f"[{kind}] {path.name}: {summ['rows_valid']}/{summ['rows_total']} linhas válidas")
    for e in summ["errors"][:20]:
        print(f"  linha {e['row']} {e['field']}: {e['message']}")
    if not yes:
        print("Pré-visualização apenas. Use --yes para importar.")
        return 0
    with session_scope(s.active_db_path) as db:
        cfg = load_config(db)
        res = imports.commit_import(db, parsed, filename=path.name, allow_partial=allow_partial, demo=s.demo_mode,
                                    token=parsed.sha256, ttl_hours=cfg.ttl.model_dump())
    print(f"  → {res['status']}: {res.get('rows_imported')} linhas")
    return 0


def cmd_import(a: argparse.Namespace) -> int:
    from app.core.errors import ValidationFailed

    s = _settings(a.demo)
    upgrade(s.active_db_path)
    try:
        return _import_file(s, a.kind, Path(a.file), a.allow_partial, json.loads(a.context) if a.context else None, a.yes)
    except ValidationFailed as exc:
        print(f"Erro: {exc.message}", file=sys.stderr)
        if exc.details:
            print(json.dumps(exc.details, ensure_ascii=False, indent=2, default=str)[:4000], file=sys.stderr)
        return 2


DEMO_ORDER = ["products", "shipping", "competitors", "keywords", "trends", "ads", "costs", "fx"]


def cmd_demo_seed(a: argparse.Namespace) -> int:
    s = _settings(True)
    upgrade(s.active_db_path)
    demo_dir = DATA_DIR / "demo"
    for kind in DEMO_ORDER:
        f = demo_dir / f"{kind}.csv"
        if f.exists():
            text = re.sub(r"\{\{DATE-(\d+)\}\}",
                          lambda m: (date.today() - timedelta(days=int(m.group(1)))).isoformat(),
                          f.read_text(encoding="utf-8"))
            rc = _import_file(s, kind, f, False, None, True, raw=text.encode("utf-8"))
            if rc:
                return rc
    from app.services.app_config import load_config, save_config

    with session_scope(s.active_db_path) as db:
        cfg = load_config(db)
        if cfg.fixed_costs_month_brl is None:
            save_config(db, cfg.model_copy(update={"fixed_costs_month_brl": Decimal(100),
                                                   "category_risk": {"organização doméstica": "low", "pets": "medium"}}),
                        actor="demo-seed")
    print(f"Demo pronta em {s.active_db_path}. Rode: python -m app.cli --demo research run --no-discover")
    return 0


def cmd_demo_reset(a: argparse.Namespace) -> int:
    from app.db.session import reset_engines

    s = _settings(True)
    reset_engines()
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(s.demo_db_path) + suffix)
        if p.exists():
            p.unlink()
    print("Banco demo removido.")
    return 0


def cmd_scheduler(a: argparse.Namespace) -> int:
    from app.jobs.scheduler import serve

    serve(_settings(a.demo))
    return 0


def cmd_backup(a: argparse.Namespace) -> int:
    s = _settings(a.demo)
    out = Path(a.out) if a.out else DATA_DIR / "backups" / f"global_hunter-{datetime.now():%Y%m%d-%H%M%S}.db"
    out.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(s.active_db_path)
    dst = sqlite3.connect(out)
    with dst:
        src.backup(dst)  # API online de backup do SQLite (consistente com WAL)
    src.close()
    dst.close()
    print(f"Backup salvo em {out}. Para restaurar: pare os serviços e copie o arquivo para {s.active_db_path}")
    return 0


def cmd_openapi(a: argparse.Namespace) -> int:
    from app.main import create_app

    out = Path(a.out) if a.out else REPO_ROOT / "frontend" / "lib" / "openapi.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OpenAPI salvo em {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m app.cli", description="Global Hunter AI — CLI local")
    p.add_argument("--demo", action="store_true", default=None, help="usar o banco de DEMONSTRAÇÃO (isolado)")
    sub = p.add_subparsers(dest="cmd", required=True)

    db = sub.add_parser("db").add_subparsers(dest="sub", required=True)
    db.add_parser("upgrade").set_defaults(fn=cmd_db_upgrade)

    pr = sub.add_parser("providers").add_subparsers(dest="sub", required=True)
    pr.add_parser("status").set_defaults(fn=cmd_providers)

    rs = sub.add_parser("research").add_subparsers(dest="sub", required=True)
    run = rs.add_parser("run")
    run.add_argument("--countries")
    run.add_argument("--max-products", type=int)
    run.add_argument("--max-quoted", type=int)
    run.add_argument("--no-discover", action="store_true", help="não consultar a CJ; usar só dados já no banco")
    run.set_defaults(fn=cmd_research_run)
    st = rs.add_parser("status")
    st.add_argument("run_id", type=int)
    st.set_defaults(fn=cmd_research_status)
    cc = rs.add_parser("cancel")
    cc.add_argument("run_id", type=int)
    cc.set_defaults(fn=cmd_research_cancel)

    rp = sub.add_parser("reports").add_subparsers(dest="sub", required=True)
    ex = rp.add_parser("export")
    ex.add_argument("run_id", type=int)
    ex.add_argument("--format", choices=["markdown", "csv"], default="markdown")
    ex.add_argument("--out")
    ex.set_defaults(fn=cmd_report)

    im = sub.add_parser("import")
    im.add_argument("kind")
    im.add_argument("file")
    im.add_argument("--allow-partial", action="store_true")
    im.add_argument("--context", help='JSON, ex.: {"market":"US","product_name":"..."} (Trends nativo)')
    im.add_argument("--yes", action="store_true", help="confirmar importação após a pré-visualização")
    im.set_defaults(fn=cmd_import)

    dm = sub.add_parser("demo").add_subparsers(dest="sub", required=True)
    dm.add_parser("seed").set_defaults(fn=cmd_demo_seed)
    dm.add_parser("reset").set_defaults(fn=cmd_demo_reset)

    sc = sub.add_parser("scheduler").add_subparsers(dest="sub", required=True)
    sc.add_parser("run").set_defaults(fn=cmd_scheduler)

    bk = sub.add_parser("backup")
    bk.add_argument("--out")
    bk.set_defaults(fn=cmd_backup)

    oa = sub.add_parser("openapi")
    oa.add_argument("--out")
    oa.set_defaults(fn=cmd_openapi)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging(get_settings().log_level)
    return int(args.fn(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
