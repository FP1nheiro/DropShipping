from __future__ import annotations

from datetime import date, timedelta

from app.services import imports

TODAY = date.today().isoformat()


def commit(db, kind: str, text: str, **ctx):
    parsed = imports.parse_csv(kind, text.encode(), max_bytes=10**6, context=ctx or None, markets=imports.known_markets(db))
    assert not parsed.errors, parsed.errors
    return imports.commit_import(db, parsed, filename=f"{kind}.csv", allow_partial=False, demo=False, token=parsed.sha256)


def seed_real_like(db, *, with_demand: bool = True, with_costs: bool = True) -> None:
    """Fixture sintética de TESTE (não é dado real) importada pelo caminho real de CSV."""
    commit(db, "products",
           "product_name,category,supplier,supplier_product_id,supplier_variant_id,variant_sku,variant_attributes,price,"
           "currency,origin_country,weight_g,stock_qty,stock_country,gtin,url,image_url,collected_at,evidence_type,source_url\n"
           f"Test Organizer,casa,TestSupplier,T1,TV1,TSKU1,,2.00,USD,CN,150,500,CN,,https://example.com/t1,,{TODAY},observed,\n"
           f"Test Vitamin Gummies,saude,TestSupplier,T2,TV2,TSKU2,,1.00,USD,CN,50,500,CN,,https://example.com/t2,,{TODAY},observed,\n")
    commit(db, "shipping",
           "supplier,supplier_product_id,supplier_variant_id,origin_country,dest_country,postcode,method,cost,currency,"
           "days_min,days_max,processing_days,tracking,tax_status,collected_at,evidence_type,source_url\n"
           f"TestSupplier,T1,TV1,CN,US,10001,Std,3.50,USD,5,8,1,true,unknown,{TODAY},observed,\n"
           f"TestSupplier,T2,TV2,CN,US,10001,Std,3.00,USD,5,8,1,true,unknown,{TODAY},observed,\n")
    commit(db, "competitors",
           "product_id,product_name,market,url,seller,price,currency,shipping_price,bundle_qty,includes_tax,observed_at\n"
           f",Test Organizer,US,https://example.com/c1,A,29.99,USD,0,1,false,{TODAY}\n"
           f",Test Organizer,US,https://example.com/c2,B,27.99,USD,0,1,false,{TODAY}\n")
    if with_demand:
        start = (date.today() - timedelta(days=365)).isoformat()
        commit(db, "keywords",
               "product_id,product_name,market,term,language,avg_monthly_searches,competition,bid_low,bid_high,currency,"
               "period_start,period_end,match_type,source_url\n"
               f",Test Organizer,US,drawer organizer,en,20000,high,0.4,1.5,USD,{start},{TODAY},broad,\n")
    if with_costs:
        commit(db, "costs", "market,key,value,currency,source_url,verified_at,evidence_type,notes\n"
                            "*,gateway_fee_pct,0.04,,,,observed,teste\n*,gateway_fee_fixed,0.30,USD,,,observed,teste\n*,platform_fee_pct,0.02,,,,observed,teste\n"
                            "*,fx_spread_pct,0.01,,,,observed,teste\n*,loss_provision_pct,0.05,,,,observed,teste\n"
                            "US,collected_tax_rate,0,,,,observed,teste\n")
    commit(db, "fx", f"base,quote,rate,rate_date,source,source_url\nUSD,BRL,5.50,{TODAY},teste,\n")
