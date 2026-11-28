"""Importação guiada de CSV (seção 5.4): templates, validação por linha, pré-visualização e commit idempotente."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.core.money import ISO_4217, MoneyError, parse_decimal_locale
from app.models import (
    AdObservation,
    CompetitorOffer,
    CostAssumption,
    FxRate,
    ImportBatch,
    Keyword,
    Market,
    MarketSignal,
    Product,
    SupplierListing,
    TrendPoint,
)
from app.services import catalog
from app.services.csv_safety import looks_like_formula, validate_public_url
from app.services.markets import GLOBAL_ASSUMPTIONS, MARKET_ASSUMPTIONS

ISO_COUNTRIES = frozenset(
    "US CA GB AU NZ DE FR ES IT PT NL BE IE AT CH CN HK TW JP KR SG MY TH VN ID PH IN BR MX AR CL CO PE PL CZ SE "
    "NO DK FI HU RO GR TR IL AE SA ZA EG NG KE MA UA LU SK SI HR BG EE LV LT MT CY IS".split()
)
EVIDENCE_IMPORTABLE = {"observed", "estimated", "assumed"}
MAX_ROWS = 20000
MAX_ERRORS_RETURNED = 200


@dataclass
class Col:
    name: str
    required: bool = False
    kind: str = "str"  # str|decimal|int|date|datetime|currency|country|country_or_star|url|bool|enum|evidence
    choices: tuple[str, ...] = ()
    help: str = ""


@dataclass
class Template:
    kind: str
    title: str
    columns: list[Col]
    description: str
    example: list[dict[str, str]] = field(default_factory=list)

    def header(self) -> list[str]:
        return [c.name for c in self.columns]


PRODUCT_REF = [Col("product_id", kind="int", help="ID interno (ou use product_name)"),
               Col("product_name", help="Nome exato do produto já importado")]

TEMPLATES: dict[str, Template] = {t.kind: t for t in [
    Template("products", "Produtos / variantes / fornecedor", [
        Col("product_name", True), Col("category"), Col("supplier", True, help="ex.: CJdropshipping, AliExpress"),
        Col("supplier_product_id", True), Col("supplier_variant_id"), Col("variant_sku", True),
        Col("variant_attributes", help="ex.: color=black;size=M"), Col("price", True, "decimal"),
        Col("currency", True, "currency"), Col("origin_country", kind="country"), Col("weight_g", kind="decimal"),
        Col("stock_qty", kind="int"), Col("stock_country", kind="country"), Col("gtin"),
        Col("url", kind="url"), Col("image_url", kind="url"), Col("collected_at", True, "datetime"),
        Col("evidence_type", True, "evidence"), Col("source_url", kind="url"),
    ], "Catálogo de qualquer fornecedor (CJ manual, AliExpress, BigBuy, vidaXL, exportações AutoDS permitidas)."),
    Template("shipping", "Cotações de frete", [
        Col("supplier", True), Col("supplier_product_id", True), Col("supplier_variant_id"),
        Col("origin_country", True, "country"), Col("dest_country", True, "country"), Col("postcode"),
        Col("method", True), Col("cost", True, "decimal"), Col("currency", True, "currency"),
        Col("days_min", kind="int"), Col("days_max", True, "int"), Col("processing_days", kind="int"),
        Col("tracking", kind="bool"), Col("tax_status", kind="enum", choices=("ddp_confirmed", "dap", "unknown")),
        Col("collected_at", True, "datetime"), Col("evidence_type", True, "evidence"), Col("source_url", kind="url"),
    ], "Frete por variante/destino/CEP com prazo."),
    Template("competitors", "Ofertas de concorrentes", [
        *PRODUCT_REF, Col("market", True, "country"), Col("url", True, "url"), Col("seller"),
        Col("price", True, "decimal"), Col("currency", True, "currency"),
        Col("shipping_price", True, "decimal", help="0 se o frete é grátis"),
        Col("bundle_qty", kind="int"), Col("includes_tax", True, "bool", help="true se o preço já inclui tributo"),
        Col("observed_at", True, "datetime"),
    ], "Preços públicos comparáveis (3–5 por mercado). Distinguir bundle, frete e impostos."),
    Template("trends", "Google Trends (série)", [
        *PRODUCT_REF, Col("market", True, "country"), Col("term", True), Col("date", True, "date"),
        Col("value", True, "str", help="0–100 ou <1"), Col("granularity", kind="enum", choices=("day", "week", "month")),
        Col("query_id", help="agrupa pontos da mesma consulta/escala"),
    ], "Interesse relativo 0–100 (não é volume de vendas). Também aceita o multiTimeline.csv nativo."),
    Template("keywords", "Keyword Planner", [
        *PRODUCT_REF, Col("market", True, "country"), Col("term", True), Col("language", True),
        Col("avg_monthly_searches", True, "int"), Col("competition", kind="enum", choices=("low", "medium", "high")),
        Col("bid_low", kind="decimal"), Col("bid_high", kind="decimal"), Col("currency", kind="currency"),
        Col("period_start", True, "date"), Col("period_end", True, "date"), Col("match_type"),
        Col("source_url", kind="url"),
    ], "Buscas mensais estimadas. Competição é de anúncios, não saturação de varejo."),
    Template("ads", "Anúncios públicos observados", [
        *PRODUCT_REF, Col("platform", True, "enum", choices=("tiktok", "meta", "google", "other")),
        Col("ad_id", help="ID do anúncio; se vazio, usa URL canônica"), Col("url", True, "url"),
        Col("market", kind="country"), Col("advertiser"), Col("first_seen", kind="date"),
        Col("last_seen", kind="date"), Col("status", kind="enum", choices=("active", "inactive", "unknown")),
        Col("notes"),
    ], "Anúncio ativo não prova vendas; duração não prova ROAS."),
    Template("costs", "Custos, taxas e tributos (hipóteses)", [
        Col("market", True, "country_or_star", help="ISO-2 ou * para global"), Col("key", True),
        Col("value", True, "decimal"), Col("currency", kind="currency"), Col("source_url", kind="url"),
        Col("verified_at", kind="date"), Col("evidence_type", True, "evidence"), Col("notes"),
    ], "Chaves: " + ", ".join(k for k, *_ in GLOBAL_ASSUMPTIONS + MARKET_ASSUMPTIONS)
       + ". Percentuais como fração (0.2 = 20%)."),
    Template("fx", "Câmbio", [
        Col("base", True, "currency"), Col("quote", True, "currency"), Col("rate", True, "decimal"),
        Col("rate_date", True, "date"), Col("source", True), Col("source_url", kind="url"),
    ], "1 base = rate quote. Use a fonte oficial (ex.: BCB PTAX)."),
]}

COST_KEYS = {k: (unit, cur) for k, unit, cur, _ in GLOBAL_ASSUMPTIONS + MARKET_ASSUMPTIONS}
GLOBAL_KEYS = {k for k, *_ in GLOBAL_ASSUMPTIONS}


@dataclass
class RowError:
    row: int
    field: str | None
    message: str


@dataclass
class ParsedImport:
    kind: str
    sha256: str
    rows: list[dict[str, Any]]
    errors: list[RowError]
    warnings: list[RowError]
    total: int

    def summary(self) -> dict[str, Any]:
        bad_rows = {e.row for e in self.errors}
        return {
            "kind": self.kind, "token": self.sha256, "rows_total": self.total,
            "rows_valid": self.total - len(bad_rows), "rows_invalid": len(bad_rows),
            "errors": [e.__dict__ for e in self.errors[:MAX_ERRORS_RETURNED]],
            "errors_truncated": len(self.errors) > MAX_ERRORS_RETURNED,
            "warnings": [w.__dict__ for w in self.warnings[:MAX_ERRORS_RETURNED]],
            "preview": [{k: (str(v) if v is not None else None) for k, v in r.items() if not k.startswith("_")}
                        for r in self.rows[:20]],
        }


def decode_bytes(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationFailed("arquivo deve estar em UTF-8 (ou UTF-16 com BOM)") from exc


def sniff_delimiter(text: str) -> str:
    first = text.split("\n", 1)[0]
    counts = {d: first.count(d) for d in (",", ";", "\t")}
    return max(counts, key=lambda d: counts[d]) if any(counts.values()) else ","


def _parse_dt(s: str) -> datetime:
    s = s.strip().replace("Z", "+00:00")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return datetime.fromisoformat(s).replace(tzinfo=UTC).replace(tzinfo=None)
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC).replace(tzinfo=None)
    return dt


# colunas de data que registram uma observação já feita (horário de fonte no futuro não é evidência válida)
PAST_DATE_COLS = frozenset({"date", "rate_date", "verified_at", "first_seen", "last_seen"})

_INT_PLAIN = re.compile(r"-?\d+")
_INT_GROUPED_DOT = re.compile(r"-?\d{1,3}(?:\.\d{3})+")
_INT_GROUPED_COMMA = re.compile(r"-?\d{1,3}(?:,\d{3})+")


def _parse_value(col: Col, raw: str) -> Any:
    v = raw.strip()
    if col.kind == "decimal":
        d = parse_decimal_locale(v)
        return d
    if col.kind == "int":
        # aceita "1500", "1.500", "1,500", "12.100.000"; rejeita frações como "1.5" ou "1,50"
        if not (_INT_PLAIN.fullmatch(v) or _INT_GROUPED_DOT.fullmatch(v) or _INT_GROUPED_COMMA.fullmatch(v)):
            raise ValueError("inteiro inválido (frações não são aceitas)")
        return int(v.replace(".", "").replace(",", ""))
    if col.kind == "date":
        d = date.fromisoformat(v[:10])
        # +1 dia: fuso de quem coletou pode estar à frente do UTC
        if col.name in PAST_DATE_COLS and d > datetime.now(UTC).date() + timedelta(days=1):
            raise ValueError("data no futuro (a evidência precisa já ter sido observada)")
        return d
    if col.kind == "datetime":
        dt = _parse_dt(v)
        if dt > datetime.now(UTC).replace(tzinfo=None) + timedelta(minutes=5):  # mesma tolerância da análise
            raise ValueError("data/hora no futuro (a evidência precisa já ter sido observada)")
        return dt
    if col.kind == "currency":
        c = v.upper()
        if c not in ISO_4217:
            raise ValueError(f"moeda ISO 4217 não suportada: {v}")
        return c
    if col.kind in ("country", "country_or_star"):
        c = v.upper()
        if col.kind == "country_or_star" and c == "*":
            return c
        if c not in ISO_COUNTRIES:
            raise ValueError(f"país ISO 3166-1 alpha-2 inválido: {v}")
        return c
    if col.kind == "url":
        err = validate_public_url(v)
        if err:
            raise ValueError(err)
        return v
    if col.kind == "bool":
        lv = v.lower()
        if lv in ("true", "1", "sim", "yes", "y", "s"):
            return True
        if lv in ("false", "0", "nao", "não", "no", "n"):
            return False
        raise ValueError("booleano inválido (use true/false)")
    if col.kind == "enum":
        if v.lower() not in col.choices:
            raise ValueError(f"valor deve ser um de {col.choices}")
        return v.lower()
    if col.kind == "evidence":
        if v.lower() not in EVIDENCE_IMPORTABLE:
            raise ValueError(f"evidence_type deve ser um de {sorted(EVIDENCE_IMPORTABLE)}")
        return v.lower()
    if len(v) > 500:
        raise ValueError("texto longo demais (máx 500)")
    if looks_like_formula(v):
        raise ValueError("conteúdo parece fórmula de planilha; remova o prefixo =,+,@")
    return v


def parse_trends_native(text: str) -> tuple[list[dict[str, str]], list[str]] | None:
    """multiTimeline.csv do Google Trends: 'Category: ...', linha vazia, 'Week,term: (Country)'."""
    lines = [ln for ln in text.splitlines()]
    if not lines or not lines[0].lower().startswith(("category:", "categoria:")):
        return None
    body = [ln for ln in lines[1:] if ln.strip()]
    if not body:
        return [], []
    reader = list(csv.reader(body))
    header = reader[0]
    gran_label = header[0].strip().lower()
    gran = {"week": "week", "semana": "week", "day": "day", "dia": "day", "month": "month", "mês": "month"}.get(
        gran_label, "week")
    terms = []
    for h in header[1:]:
        m = re.match(r"(.+?):\s*\((.+)\)\s*$", h)
        terms.append((m.group(1) if m else h).strip())
    qid = hashlib.sha256(text.encode()).hexdigest()[:16]
    rows: list[dict[str, str]] = []
    for r in reader[1:]:
        for i, t in enumerate(terms, start=1):
            if i < len(r):
                rows.append({"date": r[0], "term": t, "value": r[i], "granularity": gran, "query_id": qid})
    return rows, terms


def known_markets(db: Session) -> set[str]:
    """Mercados que o pipeline sabe analisar (tabela markets)."""
    return set(db.scalars(select(Market.code)))


def parse_csv(kind: str, raw: bytes, *, max_bytes: int, context: dict[str, Any] | None = None,
              markets: set[str] | None = None) -> ParsedImport:
    if kind not in TEMPLATES:
        raise ValidationFailed(f"tipo de importação desconhecido: {kind}", details={"kinds": sorted(TEMPLATES)})
    if len(raw) > max_bytes:
        raise ValidationFailed(f"arquivo excede {max_bytes} bytes")
    if not raw.strip():
        raise ValidationFailed("arquivo vazio")
    text = decode_bytes(raw)
    sha = hashlib.sha256(kind.encode() + b"\0" + raw + repr(sorted((context or {}).items())).encode()).hexdigest()
    tpl = TEMPLATES[kind]
    context = context or {}
    records: list[dict[str, str]]
    native = parse_trends_native(text) if kind == "trends" else None
    if native is not None:
        records = native[0]
        for r in records:
            r.setdefault("market", str(context.get("market", "")))
            r.setdefault("product_id", str(context.get("product_id", "")))
            r.setdefault("product_name", str(context.get("product_name", "")))
    else:
        reader = csv.DictReader(io.StringIO(text), delimiter=sniff_delimiter(text))
        if reader.fieldnames is None:
            raise ValidationFailed("cabeçalho ausente")
        header = [h.strip() for h in reader.fieldnames]
        unknown = [h for h in header if h not in tpl.header()]
        missing = [c.name for c in tpl.columns if c.required and c.name not in header]
        if missing or unknown:
            raise ValidationFailed("cabeçalho não confere com o template",
                                   details={"missing": missing, "unknown": unknown, "expected": tpl.header()})
        records = []
        for rec in reader:
            records.append({(k or "").strip(): (v or "") for k, v in rec.items() if k is not None})
            if len(records) > MAX_ROWS:
                raise ValidationFailed(f"máximo de {MAX_ROWS} linhas por arquivo")
    rows: list[dict[str, Any]] = []
    errors: list[RowError] = []
    for idx, rec in enumerate(records, start=2):
        out: dict[str, Any] = {"_row": idx}
        for col in tpl.columns:
            raw_v = (rec.get(col.name) or "").strip()
            if not raw_v:
                if col.required:
                    errors.append(RowError(idx, col.name, "obrigatório"))
                out[col.name] = None
                continue
            try:
                out[col.name] = _parse_value(col, raw_v)
                if col.name == "market" and markets is not None and out[col.name] not in markets | {"*"}:
                    # país ISO válido mas fora do catálogo: o sinal nunca entraria numa análise
                    out[col.name] = None
                    raise ValueError(f"mercado não suportado: {raw_v.upper()} (use um de {sorted(markets)})")
            except (ValueError, MoneyError) as exc:
                errors.append(RowError(idx, col.name, str(exc)))
                out[col.name] = None
        rows.append(out)
    _kind_rules(kind, rows, errors)
    return ParsedImport(kind, sha, rows, errors, [], len(records))


def _kind_rules(kind: str, rows: list[dict[str, Any]], errors: list[RowError]) -> None:
    for r in rows:
        n = r["_row"]
        for f in ("price", "cost", "rate", "shipping_price", "bid_low", "bid_high"):
            if r.get(f) is not None and r[f] < 0:
                errors.append(RowError(n, f, "valor negativo"))
        if kind == "fx" and r.get("rate") is not None and r["rate"] <= 0:
            errors.append(RowError(n, "rate", "taxa deve ser positiva"))
        if kind in ("competitors", "trends", "keywords", "ads") and not (r.get("product_id") or r.get("product_name")):
            errors.append(RowError(n, "product_id", "informe product_id ou product_name"))
        if kind == "shipping":
            for f in ("days_min", "days_max", "processing_days"):
                if r.get(f) is not None and r[f] < 0:
                    errors.append(RowError(n, f, "prazo negativo"))
        if kind == "shipping" and r.get("days_min") is not None and r.get("days_max") is not None \
                and r["days_min"] > r["days_max"]:
            errors.append(RowError(n, "days_min", "days_min > days_max"))
        if kind == "keywords" and r.get("period_start") and r.get("period_end") and r["period_start"] > r["period_end"]:
            errors.append(RowError(n, "period_start", "período invertido"))
        if kind == "keywords" and (r.get("bid_low") is not None or r.get("bid_high") is not None) and not r.get("currency"):
            errors.append(RowError(n, "currency", "lances exigem moeda"))
        if kind == "trends" and r.get("value") is not None:
            v = str(r["value"]).strip()
            if v != "<1":
                try:
                    d = Decimal(v)
                    if d < 0 or d > 100:
                        raise ValueError
                except Exception:  # noqa: BLE001
                    errors.append(RowError(n, "value", "valor Trends deve ser 0–100 ou <1"))
        if kind == "costs" and r.get("key"):
            key = r["key"]
            if key not in COST_KEYS:
                errors.append(RowError(n, "key", f"chave desconhecida: {key}"))
            elif r.get("market") == "*" and key not in GLOBAL_KEYS:
                errors.append(RowError(n, "market", f"{key} é por mercado (use ISO-2)"))
            elif r.get("market") not in (None, "*") and key in GLOBAL_KEYS:
                errors.append(RowError(n, "market", f"{key} é global (use *)"))
            unit = COST_KEYS.get(key, ("", None))[0]
            if r.get("value") is not None and r["value"] < 0:
                # mesma regra da API: custo negativo viraria crédito e inflaria margem/contribuição
                errors.append(RowError(n, "value", "valor negativo"))
            elif unit == "pct" and r.get("value") is not None and not (Decimal(0) <= r["value"] < Decimal(1)):
                errors.append(RowError(n, "value", "percentual como fração entre 0 e 1"))
            if unit == "money" and not r.get("currency"):
                errors.append(RowError(n, "currency", "valor monetário exige moeda"))


# ------------------------------------------------------------------ commit


def _resolve_product(db: Session, r: dict[str, Any]) -> Product | None:
    if r.get("product_id"):
        return db.get(Product, r["product_id"])
    if r.get("product_name"):
        return catalog.find_product(db, name=r["product_name"])
    return None


def _ttl(hours: int) -> datetime:
    return datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=hours)


def commit_import(db: Session, parsed: ParsedImport, *, filename: str | None, allow_partial: bool,
                  demo: bool, token: str, ttl_hours: dict[str, int] | None = None) -> dict[str, Any]:
    if token != parsed.sha256:
        raise ValidationFailed("token de pré-visualização não confere; refaça a pré-visualização")
    existing = db.scalar(select(ImportBatch).where(ImportBatch.kind == parsed.kind, ImportBatch.sha256 == parsed.sha256))
    if existing:
        return {"batch_id": existing.id, "status": "already_imported", "rows_imported": existing.rows_imported}
    bad_rows = {e.row for e in parsed.errors}
    if bad_rows and not allow_partial:
        raise ValidationFailed("há linhas inválidas; corrija ou confirme importação parcial",
                               details=parsed.summary()["errors"])
    outer = db.begin_nested()  # tudo-ou-nada: falha desfaz também o ImportBatch
    try:
        batch = ImportBatch(kind=parsed.kind, filename=(filename or "")[:255], sha256=parsed.sha256,
                            rows_total=parsed.total, rows_imported=0, rows_rejected=len(bad_rows))
        db.add(batch)
        db.flush()
        handler = _HANDLERS[parsed.kind]
        imported = 0
        row_errors: list[dict[str, Any]] = []
        ttl = ttl_hours or {}
        for r in parsed.rows:
            if r["_row"] in bad_rows:
                continue
            ev_type = "demo" if demo else (r.get("evidence_type") or "observed")
            try:
                with db.begin_nested():
                    ok = handler(db, r, batch.id, ev_type, ttl)
            except ValidationFailed as exc:
                row_errors.append({"row": r["_row"], "field": None, "message": exc.message})
                continue
            if ok:
                imported += 1
        if row_errors and not allow_partial:
            raise ValidationFailed("falha ao resolver referências; nada foi importado", details=row_errors)
        batch.rows_imported = imported
        batch.rows_rejected = len(bad_rows) + len(row_errors)
        db.flush()
    except Exception:
        outer.rollback()
        raise
    outer.commit()
    return {"batch_id": batch.id, "status": "imported", "rows_imported": imported,
            "rows_rejected": batch.rows_rejected, "reference_errors": row_errors}


def _h_products(db: Session, r: dict, batch_id: int, ev_type: str, ttl: dict) -> bool:
    supplier_name = r["supplier"]
    provider = catalog.normalize_name(supplier_name).replace(" ", "_")[:40] or "manual"
    collected = r["collected_at"]
    ev = catalog.new_evidence(db, provider=f"csv:{provider}", evidence_type=ev_type, source_url=r.get("source_url") or r.get("url"),
                              source_ref=f"{r['supplier_product_id']}/{r.get('supplier_variant_id') or r['variant_sku']}",
                              observed_at=collected, units=r["currency"], import_batch_id=batch_id,
                              expires_at=collected + timedelta(hours=ttl.get("price_hours", 72)), raw=r)
    product = catalog.upsert_product(db, name=r["product_name"], category=r.get("category"), provider=provider,
                                     external_id=r["supplier_product_id"], gtin=r.get("gtin"),
                                     image_url=r.get("image_url"), image_source=supplier_name if r.get("image_url") else None)
    attrs: dict[str, str] = {}
    for part in (r.get("variant_attributes") or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            attrs[k.strip()[:40]] = v.strip()[:80]
    variant = catalog.upsert_variant(db, product, sku=r["variant_sku"], attributes=attrs, weight_g=r.get("weight_g"))
    supplier = catalog.get_or_create_supplier(db, supplier_name, provider)
    listing = catalog.upsert_listing(db, supplier=supplier, variant=variant, provider=provider,
                                     external_id=r["supplier_product_id"],
                                     external_variant_id=r.get("supplier_variant_id") or r["variant_sku"],
                                     price=r["price"], currency=r["currency"], origin_country=r.get("origin_country"),
                                     url=r.get("url"), evidence=ev)
    if r.get("stock_qty") is not None:
        ev_stock = catalog.new_evidence(db, provider=f"csv:{provider}", evidence_type=ev_type,
                                        source_url=r.get("source_url") or r.get("url"), observed_at=collected,
                                        geo=r.get("stock_country"), units="unidades", import_batch_id=batch_id,
                                        expires_at=collected + timedelta(hours=ttl.get("inventory_hours", 24)))
        catalog.add_inventory(db, listing, country_code=r.get("stock_country"), quantity=r["stock_qty"], evidence=ev_stock,
                              collected_at=collected)
    return True


def _find_listing(db: Session, r: dict) -> SupplierListing:
    provider = catalog.normalize_name(r["supplier"]).replace(" ", "_")[:40]
    q = select(SupplierListing).where(SupplierListing.provider == provider,
                                      SupplierListing.external_id == r["supplier_product_id"])
    if r.get("supplier_variant_id"):
        q = q.where(SupplierListing.external_variant_id == r["supplier_variant_id"])
    found = list(db.scalars(q.limit(2)))
    if not found:
        raise ValidationFailed(f"listing não encontrado para {r['supplier']} {r['supplier_product_id']}: importe o produto antes")
    if len(found) > 1:
        raise ValidationFailed("produto com várias variantes: informe supplier_variant_id")
    return found[0]


def _h_shipping(db: Session, r: dict, batch_id: int, ev_type: str, ttl: dict) -> bool:
    listing = _find_listing(db, r)
    collected = r["collected_at"]
    valid_until = collected + timedelta(hours=ttl.get("shipping_hours", 24))
    ev = catalog.new_evidence(db, provider=f"csv:{listing.provider}", evidence_type=ev_type, source_url=r.get("source_url"),
                              geo=r["dest_country"], units=r["currency"], observed_at=collected,
                              import_batch_id=batch_id, expires_at=valid_until, raw=r)
    catalog.add_shipping_quote(db, listing, origin_country=r["origin_country"], dest_country=r["dest_country"],
                               postcode=r.get("postcode"), method=r["method"], cost=r["cost"], currency=r["currency"],
                               days_min=r.get("days_min"), days_max=r["days_max"], processing_days=r.get("processing_days"),
                               tracking=r.get("tracking"), tax_status=r.get("tax_status") or "unknown",
                               evidence_id=ev.id, collected_at=collected, valid_until=valid_until)
    return True


def _need_product(db: Session, r: dict) -> Product:
    p = _resolve_product(db, r)
    if p is None:
        raise ValidationFailed(f"produto não encontrado: {r.get('product_id') or r.get('product_name')}")
    return p


def _h_competitors(db: Session, r: dict, batch_id: int, ev_type: str, ttl: dict) -> bool:
    p = _need_product(db, r)
    ev = catalog.new_evidence(db, provider="csv:competitor", evidence_type=ev_type, source_url=r["url"],
                              geo=r["market"], units=r["currency"], observed_at=r["observed_at"], import_batch_id=batch_id,
                              expires_at=r["observed_at"] + timedelta(hours=ttl.get("competitors_hours", 168)))
    existing = db.scalar(select(CompetitorOffer).where(CompetitorOffer.product_id == p.id,
                                                       CompetitorOffer.market == r["market"],
                                                       CompetitorOffer.url == r["url"]))
    obj = existing or CompetitorOffer(product_id=p.id, market=r["market"], url=r["url"])
    obj.seller, obj.price, obj.currency = r.get("seller"), r["price"], r["currency"]
    obj.shipping_price, obj.bundle_qty = r.get("shipping_price"), r.get("bundle_qty") or 1
    obj.includes_tax, obj.observed_at, obj.evidence_id = r.get("includes_tax"), r["observed_at"], ev.id
    db.add(obj)
    return True


def _h_trends(db: Session, r: dict, batch_id: int, ev_type: str, ttl: dict) -> bool:
    p = _need_product(db, r)
    qid = r.get("query_id") or f"batch{batch_id}"
    val = str(r["value"]).strip()
    below = val == "<1"
    seen = datetime.combine(r["date"], datetime.max.time()) if isinstance(r["date"], date) else None
    ev = catalog.new_evidence(db, provider="csv:google_trends", evidence_type=ev_type,
                              source_url="https://trends.google.com/", geo=r["market"], units="indice_relativo_0_100",
                              import_batch_id=batch_id, notes=f"query_id={qid}; escala relativa à consulta",
                              observed_at=seen,
                              expires_at=(seen or datetime.now(UTC).replace(tzinfo=None))
                              + timedelta(hours=ttl.get("trends_hours", 168)))
    existing = db.scalar(select(TrendPoint).where(TrendPoint.product_id == p.id, TrendPoint.market == r["market"],
                                                  TrendPoint.term == r["term"], TrendPoint.query_id == qid,
                                                  TrendPoint.point_date == r["date"]))
    if existing:
        return False
    db.add(TrendPoint(product_id=p.id, market=r["market"], term=r["term"], query_id=qid,
                      granularity=r.get("granularity") or "week", point_date=r["date"],
                      value=Decimal(0) if below else Decimal(val), below_one=below, evidence_id=ev.id))
    return True


def _h_keywords(db: Session, r: dict, batch_id: int, ev_type: str, ttl: dict) -> bool:
    p = _need_product(db, r)
    if ev_type == "observed":
        ev_type = "estimated"  # Keyword Planner publica estimativas
    ev = catalog.new_evidence(db, provider="csv:google_ads_kp", evidence_type=ev_type, source_url=r.get("source_url"),
                              geo=r["market"], units="buscas_mensais_estimadas", import_batch_id=batch_id,
                              period_start=datetime.combine(r["period_start"], datetime.min.time()),
                              period_end=datetime.combine(r["period_end"], datetime.min.time()),
                              expires_at=datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=ttl.get("keywords_hours", 720)))
    if not db.scalar(select(Keyword).where(Keyword.product_id == p.id, Keyword.term == r["term"],
                                           Keyword.language == r["language"])):
        db.add(Keyword(product_id=p.id, term=r["term"], language=r["language"]))
    existing = db.scalar(select(MarketSignal).where(
        MarketSignal.product_id == p.id, MarketSignal.market == r["market"], MarketSignal.metric == "kp_avg_monthly_searches",
        MarketSignal.source == "google_ads_kp", MarketSignal.term == r["term"],
        MarketSignal.period_start == r["period_start"], MarketSignal.period_end == r["period_end"]))
    sig = existing or MarketSignal(product_id=p.id, market=r["market"], term=r["term"], metric="kp_avg_monthly_searches",
                                   source="google_ads_kp", period_start=r["period_start"], period_end=r["period_end"],
                                   unit="buscas/mês")
    sig.value = Decimal(r["avg_monthly_searches"])
    sig.methodology = f"Keyword Planner; match={r.get('match_type') or 'n/d'}; competição de anúncios≠saturação"
    sig.extra = {"competition": r.get("competition"), "bid_low": str(r["bid_low"]) if r.get("bid_low") is not None else None,
                 "bid_high": str(r["bid_high"]) if r.get("bid_high") is not None else None, "currency": r.get("currency"),
                 "language": r["language"]}
    sig.evidence_id = ev.id
    db.add(sig)
    return True


def _h_ads(db: Session, r: dict, batch_id: int, ev_type: str, ttl: dict) -> bool:
    p = _need_product(db, r)
    ref = (r.get("ad_id") or r["url"]).strip()
    ev = catalog.new_evidence(db, provider=f"csv:ads_{r['platform']}", evidence_type=ev_type, source_url=r["url"],
                              geo=r.get("market"), import_batch_id=batch_id, units="anuncio")
    market = r.get("market")
    existing = db.scalar(select(AdObservation).where(
        AdObservation.product_id == p.id, AdObservation.platform == r["platform"], AdObservation.canonical_ref == ref,
        AdObservation.market == market if market else AdObservation.market.is_(None)))
    obj = existing or AdObservation(product_id=p.id, platform=r["platform"], canonical_ref=ref, market=market)
    obj.url, obj.advertiser = r["url"], r.get("advertiser")
    obj.first_seen = min(filter(None, [obj.first_seen, r.get("first_seen")]), default=None)
    obj.last_seen = max(filter(None, [obj.last_seen, r.get("last_seen")]), default=None)
    obj.status, obj.metrics, obj.evidence_id = r.get("status"), {"notes": r.get("notes")}, ev.id
    db.add(obj)
    return True


def _h_costs(db: Session, r: dict, batch_id: int, ev_type: str, ttl: dict) -> bool:
    market = r["market"]
    if market != "*" and db.get(Market, market) is None:
        raise ValidationFailed(f"mercado não cadastrado: {market}")
    unit, cur = COST_KEYS[r["key"]]
    ev = catalog.new_evidence(db, provider="csv:costs", evidence_type=ev_type, source_url=r.get("source_url"),
                              geo=None if market == "*" else market, units=unit, import_batch_id=batch_id,
                              notes=r.get("notes"))
    obj = db.scalar(select(CostAssumption).where(CostAssumption.market == market, CostAssumption.key == r["key"]))
    obj = obj or CostAssumption(market=market, key=r["key"], unit=unit)
    obj.value, obj.currency = r["value"], r.get("currency") or cur
    obj.evidence_type, obj.source_url, obj.verified_at = ev_type, r.get("source_url"), r.get("verified_at")
    obj.notes, obj.evidence_id = r.get("notes"), ev.id
    db.add(obj)
    return True


def _h_fx(db: Session, r: dict, batch_id: int, ev_type: str, ttl: dict) -> bool:
    ev = catalog.new_evidence(db, provider=f"csv:fx:{r['source']}", evidence_type=ev_type, source_url=r.get("source_url"),
                              units=f"{r['quote']}/{r['base']}", import_batch_id=batch_id,
                              observed_at=datetime.combine(r["rate_date"], datetime.min.time()))
    existing = db.scalar(select(FxRate).where(FxRate.base == r["base"], FxRate.quote == r["quote"],
                                              FxRate.rate_date == r["rate_date"], FxRate.source == r["source"]))
    if existing:
        existing.rate, existing.evidence_id = r["rate"], ev.id
    else:
        db.add(FxRate(base=r["base"], quote=r["quote"], rate=r["rate"], rate_date=r["rate_date"], source=r["source"],
                      evidence_id=ev.id))
    return True


_HANDLERS: dict[str, Callable[[Session, dict, int, str, dict], bool]] = {
    "products": _h_products, "shipping": _h_shipping, "competitors": _h_competitors, "trends": _h_trends,
    "keywords": _h_keywords, "ads": _h_ads, "costs": _h_costs, "fx": _h_fx,
}


def template_csv(kind: str) -> str:
    tpl = TEMPLATES[kind]
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerow(tpl.header())
    return buf.getvalue()


def templates_info() -> list[dict[str, Any]]:
    return [{"kind": t.kind, "title": t.title, "description": t.description,
             "columns": [{"name": c.name, "required": c.required, "type": c.kind, "choices": list(c.choices),
                          "help": c.help} for c in t.columns]} for t in TEMPLATES.values()]
