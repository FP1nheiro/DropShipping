import pytest
from sqlalchemy import func, select

from app.core.errors import ValidationFailed
from app.models import CostAssumption, Evidence, Product, ShippingQuote, TrendPoint
from app.services import imports

PRODUCTS = (
    "product_name,category,supplier,supplier_product_id,supplier_variant_id,variant_sku,variant_attributes,price,currency,"
    "origin_country,weight_g,stock_qty,stock_country,gtin,url,image_url,collected_at,evidence_type,source_url\n"
    "Organizador X,casa,AliExpress,AE1,V1,SKU1,cor=preto,\"2,50\",USD,CN,100,50,CN,,https://www.aliexpress.com/item/1.html,,2026-11-27,observed,\n"
)


def commit(db, kind, text, **kw):
    parsed = imports.parse_csv(kind, text.encode(), max_bytes=10**6, context=kw.pop("context", None))
    return parsed, imports.commit_import(db, parsed, filename="t.csv", allow_partial=kw.get("allow_partial", False),
                                         demo=kw.get("demo", False), token=parsed.sha256)


def test_products_import_with_provenance_and_locale_decimal(db):
    parsed, res = commit(db, "products", PRODUCTS)
    assert res["rows_imported"] == 1 and not parsed.errors
    p = db.scalar(select(Product))
    lst = p.variants[0]
    assert p.name == "Organizador X"
    ev = db.get(Evidence, db.scalar(select(Evidence.id).where(Evidence.provider == "csv:aliexpress")))
    assert ev.evidence_type == "observed" and ev.import_batch_id == res["batch_id"]
    assert lst.sku == "SKU1"


def test_commit_is_idempotent(db):
    _, r1 = commit(db, "products", PRODUCTS)
    parsed, r2 = commit(db, "products", PRODUCTS)
    assert r2["status"] == "already_imported" and r2["batch_id"] == r1["batch_id"]
    assert db.scalar(select(func.count()).select_from(Product)) == 1


def test_semicolon_delimiter_and_bom(db):
    text = "﻿" + PRODUCTS.replace(",", ";").replace('"2;50"', "2,50")
    parsed = imports.parse_csv("products", text.encode("utf-8"), max_bytes=10**6)
    assert not parsed.errors and parsed.rows[0]["price"] == imports.Decimal("2.50")


@pytest.mark.parametrize("field,value,msg", [
    ("currency", "XYZ", "moeda"), ("origin_country", "ZZ", "país"), ("url", "javascript:alert(1)", "http"),
    ("url", "http://192.168.0.1/x", "privado"), ("url", "http://localhost/x", "privado"),
    ("url", "https://user:pw@example.com", "credenciais"), ("price", "abc", "inválido"),
    ("product_name", "=HYPERLINK(\"http://x\")", "fórmula"), ("collected_at", "ontem", ""),
])
def test_invalid_values_reported_per_row(db, field, value, msg):
    header, row = PRODUCTS.strip().split("\n")
    cols = header.split(",")
    vals = row.replace('"2,50"', "2.50").split(",")
    vals[cols.index(field)] = value if "," not in value else f'"{value}"'
    parsed = imports.parse_csv("products", (header + "\n" + ",".join(vals) + "\n").encode(), max_bytes=10**6)
    errs = [e for e in parsed.errors if e.field == field]
    assert errs and errs[0].row == 2 and msg in errs[0].message
    with pytest.raises(ValidationFailed):
        imports.commit_import(db, parsed, filename=None, allow_partial=False, demo=False, token=parsed.sha256)


def test_partial_import_requires_explicit_flag(db):
    text = PRODUCTS + PRODUCTS.split("\n")[1].replace("AE1", "AE2").replace("USD", "XXX") + "\n"
    parsed = imports.parse_csv("products", text.encode(), max_bytes=10**6)
    assert parsed.summary()["rows_invalid"] == 1
    with pytest.raises(ValidationFailed):
        imports.commit_import(db, parsed, filename=None, allow_partial=False, demo=False, token=parsed.sha256)
    res = imports.commit_import(db, parsed, filename=None, allow_partial=True, demo=False, token=parsed.sha256)
    assert res["rows_imported"] == 1 and res["rows_rejected"] == 1


def test_header_mismatch_and_missing_required():
    with pytest.raises(ValidationFailed) as e:
        imports.parse_csv("products", b"foo,bar\n1,2\n", max_bytes=10**6)
    assert "missing" in e.value.details


def test_large_upload_rejected():
    with pytest.raises(ValidationFailed):
        imports.parse_csv("products", b"x" * 2000, max_bytes=1000)


def test_token_mismatch(db):
    parsed = imports.parse_csv("products", PRODUCTS.encode(), max_bytes=10**6)
    with pytest.raises(ValidationFailed):
        imports.commit_import(db, parsed, filename=None, allow_partial=False, demo=False, token="bad")


def test_unknown_kind():
    with pytest.raises(ValidationFailed):
        imports.parse_csv("orders", b"a\n1", max_bytes=100)


def test_demo_evidence_type_cannot_be_imported_in_real():
    text = PRODUCTS.replace(",observed,", ",demo,")
    parsed = imports.parse_csv("products", text.encode(), max_bytes=10**6)
    assert any(e.field == "evidence_type" for e in parsed.errors)


def test_shipping_requires_existing_listing(db):
    ship = ("supplier,supplier_product_id,supplier_variant_id,origin_country,dest_country,postcode,method,cost,currency,"
            "days_min,days_max,processing_days,tracking,tax_status,collected_at,evidence_type,source_url\n"
            "AliExpress,AE1,V1,CN,US,10001,Std,3.10,USD,7,12,2,true,unknown,2026-11-27T10:00:00Z,observed,\n")
    with pytest.raises(ValidationFailed):
        commit(db, "shipping", ship)
    commit(db, "products", PRODUCTS)
    _, res = commit(db, "shipping", ship)
    q = db.scalar(select(ShippingQuote))
    assert res["rows_imported"] == 1 and q.days_max == 12 and q.valid_until is not None


def test_costs_validation(db):
    bad = "market,key,value,currency,source_url,verified_at,evidence_type,notes\n*,gateway_fee_pct,4.9,,,,assumed,\n"
    parsed = imports.parse_csv("costs", bad.encode(), max_bytes=10**6)
    assert any("fração" in e.message for e in parsed.errors)
    wrong_scope = "market,key,value,currency,source_url,verified_at,evidence_type,notes\nUS,gateway_fee_pct,0.04,,,,assumed,\n"
    assert imports.parse_csv("costs", wrong_scope.encode(), max_bytes=10**6).errors
    ok = ("market,key,value,currency,source_url,verified_at,evidence_type,notes\n"
          "DE,collected_tax_rate,0.19,,https://taxation-customs.ec.europa.eu/,2026-11-27,observed,IVA padrão\n")
    commit(db, "costs", ok)
    a = db.scalar(select(CostAssumption).where(CostAssumption.market == "DE", CostAssumption.key == "collected_tax_rate"))
    assert a.value == imports.Decimal("0.19") and a.evidence_type == "observed"


def test_google_trends_native_multitimeline(db):
    commit(db, "products", PRODUCTS)
    native = ("Category: All categories\n\nWeek,drawer organizer: (United States)\n"
              "2026-09-07,40\n2026-09-14,<1\n2026-09-21,55\n")
    parsed, res = commit(db, "trends", native, context={"market": "US", "product_name": "Organizador X"})
    assert res["rows_imported"] == 3
    pts = list(db.scalars(select(TrendPoint).order_by(TrendPoint.point_date)))
    assert pts[1].below_one is True and pts[0].granularity == "week" and pts[0].term == "drawer organizer"


def test_competitor_unknown_product_reference_fails_atomically(db):
    text = ("product_id,product_name,market,url,seller,price,currency,shipping_price,bundle_qty,includes_tax,observed_at\n"
            ",Inexistente,US,https://example.com/a,s,10,USD,0,1,false,2026-11-27\n")
    with pytest.raises(ValidationFailed):
        commit(db, "competitors", text)


def test_template_csv_header_only():
    assert imports.template_csv("fx").strip() == "base,quote,rate,rate_date,source,source_url"


@pytest.mark.parametrize("raw,expected", [("1500", 1500), ("1.500", 1500), ("1,500", 1500), ("12.100.000", 12100000), ("-3", -3)])
def test_int_column_accepts_thousand_separators(raw, expected):
    assert imports._parse_value(imports.Col("x", kind="int"), raw) == expected


@pytest.mark.parametrize("raw", ["1.5", "1,50", "1.5000", "12.10", "abc", "1.500,5"])
def test_int_column_rejects_fractions(raw):
    with pytest.raises(ValueError):
        imports._parse_value(imports.Col("x", kind="int"), raw)


def test_fractional_stock_is_row_error_not_inflated(db):
    bad = PRODUCTS.replace(",100,50,CN,", ",100,1.5,CN,")
    parsed = imports.parse_csv("products", bad.encode(), max_bytes=10**6)
    assert any(e.field == "stock_qty" for e in parsed.errors)


def test_trends_without_market_is_row_error_not_server_error():
    # CSV padrão sem a coluna market é recusado no cabeçalho; multiTimeline sem contexto vira erro de linha
    with pytest.raises(ValidationFailed):
        imports.parse_csv("trends", b"product_name,term,date,value\nX,t,2026-11-01,50\n", max_bytes=10**6)
    native = "Category: All categories\n\nWeek,drawer organizer: (United States)\n2026-11-01,50\n"
    parsed = imports.parse_csv("trends", native.encode(), max_bytes=10**6, context={"product_name": "X"})
    assert parsed.errors and all(e.field == "market" for e in parsed.errors)


def test_old_trends_series_is_aged_by_source_date_not_upload(db):
    """Série Trends antiga importada hoje: idade pela data do último ponto, então não recebe frescor cheio."""
    from datetime import date, timedelta

    from app.services.analysis import _trend_age_h

    old = date.today() - timedelta(days=200)
    commit(db, "products", PRODUCTS)
    rows = "".join(f"Organizador X,US,drawer organizer,{(old - timedelta(weeks=i)).isoformat()},50\n" for i in range(3))
    commit(db, "trends", "product_name,market,term,date,value\n" + rows)
    pts = list(db.scalars(select(TrendPoint)))
    ev = db.get(Evidence, pts[0].evidence_id)
    assert ev.observed_at is not None and ev.observed_at.date() <= old
    assert ev.expires_at < ev.collected_at  # já vencida na origem
    assert _trend_age_h(pts, ev) > 24 * 190


def test_negative_money_assumption_rejected_in_csv(db):
    """Tarifa fixa negativa viraria crédito na análise: erro de linha, nada gravado."""
    bad = "market,key,value,currency,source_url,verified_at,evidence_type,notes\n*,gateway_fee_fixed,-0.30,USD,,,assumed,\n"
    parsed = imports.parse_csv("costs", bad.encode(), max_bytes=10**6)
    assert [(e.field, e.message) for e in parsed.errors] == [("value", "valor negativo")]
    with pytest.raises(ValidationFailed):
        imports.commit_import(db, parsed, filename="t.csv", allow_partial=False, demo=False, token=parsed.sha256)


def test_market_outside_catalog_is_row_error(db):
    """País ISO válido mas sem Market configurado: o sinal nunca seria analisado, então não importa."""
    from tests.integration.helpers import seed_real_like

    seed_real_like(db)
    markets = imports.known_markets(db)
    assert "BR" not in markets and "US" in markets
    row = {"product_name": "Test Organizer", "market": "BR", "term": "organizador", "language": "pt",
           "avg_monthly_searches": "1000", "period_start": "2025-11-01", "period_end": "2026-10-31"}
    header = imports.TEMPLATES["keywords"].header()
    text = ",".join(header) + "\n" + ",".join(row.get(h, "") for h in header) + "\n"
    parsed = imports.parse_csv("keywords", text.encode(), max_bytes=10**6, markets=markets)
    assert [(e.field, "não suportado" in e.message) for e in parsed.errors] == [("market", True)]
    ok_text = text.replace(",BR,", ",US,")
    assert not imports.parse_csv("keywords", ok_text.encode(), max_bytes=10**6, markets=markets).errors


@pytest.mark.parametrize("field,value", [("days_max", "-1"), ("processing_days", "-2"), ("days_min", "-3")])
def test_shipping_negative_days_rejected(field, value):
    row = {"supplier": "cj", "supplier_product_id": "P1", "origin_country": "CN", "dest_country": "US", "method": "X",
           "cost": "5", "currency": "USD", "days_min": "", "days_max": "10", "processing_days": "",
           "collected_at": "2026-11-27", "evidence_type": "observed"}
    row[field] = value
    header = imports.TEMPLATES["shipping"].header()
    text = ",".join(header) + "\n" + ",".join(row.get(h, "") for h in header) + "\n"
    parsed = imports.parse_csv("shipping", text.encode(), max_bytes=10**6)
    assert any(e.field == field and "negativo" in e.message for e in parsed.errors), parsed.errors


def test_competitor_requires_explicit_includes_tax():
    text = ("product_id,product_name,market,url,seller,price,currency,shipping_price,bundle_qty,includes_tax,observed_at\n"
            ",X,US,https://example.com/a,s,10,USD,0,1,,2026-11-27\n")
    parsed = imports.parse_csv("competitors", text.encode(), max_bytes=10**6)
    assert [(e.field, e.message) for e in parsed.errors] == [("includes_tax", "obrigatório")]


def test_future_source_timestamps_rejected():
    """Horário de fonte no futuro passaria no TTL como se fosse fresco."""
    from datetime import date, timedelta

    future = (date.today() + timedelta(days=30)).isoformat()
    text = ("base,quote,rate,rate_date,source,source_url\n" f"USD,BRL,5.50,{future},teste,\n")
    parsed = imports.parse_csv("fx", text.encode(), max_bytes=10**6)
    assert [e.field for e in parsed.errors] == ["rate_date"]
    comp = ("product_id,product_name,market,url,seller,price,currency,shipping_price,bundle_qty,includes_tax,observed_at\n"
            f",X,US,https://example.com/a,s,10,USD,0,1,true,{future}\n")
    parsed = imports.parse_csv("competitors", comp.encode(), max_bytes=10**6)
    assert [e.field for e in parsed.errors] == ["observed_at"]


def test_same_ad_in_two_markets_keeps_both_observations(db):
    """Mesmo ad_id observado em US e GB (ou ligado a outro produto) não sobrescreve a observação anterior."""
    from app.models import AdObservation
    from tests.integration.helpers import commit, seed_real_like

    seed_real_like(db)
    header = imports.TEMPLATES["ads"].header()

    def row(market: str) -> str:
        vals = {"product_name": "Test Organizer", "platform": "meta", "ad_id": "AD-1", "url": "https://example.com/ad/1",
                "market": market, "first_seen": "2026-11-01", "last_seen": "2026-11-20"}
        return ",".join(vals.get(h, "") for h in header)

    commit(db, "ads", ",".join(header) + "\n" + row("US") + "\n")
    commit(db, "ads", ",".join(header) + "\n" + row("GB") + "\n")
    commit(db, "ads", ",".join(header) + "\n" + row("US").replace("2026-11-20", "2026-11-25") + "\n")
    obs = {o.market: o for o in db.scalars(select(AdObservation).where(AdObservation.canonical_ref == "AD-1"))}
    assert set(obs) == {"US", "GB"}
    assert str(obs["US"].last_seen) == "2026-11-25"  # reimportação no mesmo mercado atualiza, não duplica


def test_competitor_requires_explicit_shipping_price():
    text = ("product_id,product_name,market,url,seller,price,currency,shipping_price,bundle_qty,includes_tax,observed_at\n"
            ",X,US,https://example.com/a,s,10,USD,,1,true,2026-11-27\n")
    parsed = imports.parse_csv("competitors", text.encode(), max_bytes=10**6)
    assert [(e.field, e.message) for e in parsed.errors] == [("shipping_price", "obrigatório")]
