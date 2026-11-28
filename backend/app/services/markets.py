"""Catálogo inicial de mercados. Perfis regulatórios são checklists NÃO verificados (operador confirma)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import CostAssumption, Market

EU_CHECKLIST = [
    {"item": "IVA/IOSS aplicável a vendas à distância", "source": "https://taxation-customs.ec.europa.eu/", "verified": False},
    {"item": "Segurança de produto (GPSR) e operador económico responsável", "source": "https://europa.eu/youreurope/business/", "verified": False},
    {"item": "Direito de devolução (14 dias) e informações ao consumidor", "source": "https://europa.eu/youreurope/business/", "verified": False},
    {"item": "EPR / embalagem quando aplicável", "source": "https://europa.eu/youreurope/business/", "verified": False},
    {"item": "DDP vs DAP: quem paga impostos na entrega", "source": "https://taxation-customs.ec.europa.eu/", "verified": False},
]
UK_CHECKLIST = [
    {"item": "VAT em mercadorias enviadas diretamente ao cliente", "source": "https://www.gov.uk/guidance/vat-and-overseas-goods-sold-directly-to-customers-in-the-uk", "verified": False},
    {"item": "Regras de importação e segurança de produto", "source": "https://www.gov.uk/", "verified": False},
]
US_CHECKLIST = [
    {"item": "Sales tax conforme nexo estadual", "source": "https://www.cbp.gov/", "verified": False},
    {"item": "Tarifas e restrições de importação (CBP) vigentes", "source": "https://www.cbp.gov/", "verified": False},
]
GENERIC = [{"item": "GST/VAT local e regras de importação de baixo valor", "source": None, "verified": False}]

# code, nome, idiomas, moeda, CEPs representativos (cobertura limitada), região
MARKETS = [
    ("US", "Estados Unidos", ["en"], "USD", ["10001", "90001"], "NA", US_CHECKLIST),
    ("CA", "Canadá", ["en", "fr"], "CAD", ["M5V 2T6", "H2X 1Y4"], "NA", GENERIC),
    ("GB", "Reino Unido", ["en"], "GBP", ["SW1A 1AA", "M1 1AE"], "EU-UK", UK_CHECKLIST),
    ("AU", "Austrália", ["en"], "AUD", ["2000", "3000"], "OC", GENERIC),
    ("NZ", "Nova Zelândia", ["en"], "NZD", ["1010"], "OC", GENERIC),
    ("DE", "Alemanha", ["de"], "EUR", ["10115", "80331"], "EU", EU_CHECKLIST),
    ("FR", "França", ["fr"], "EUR", ["75001", "69001"], "EU", EU_CHECKLIST),
    ("ES", "Espanha", ["es"], "EUR", ["28001", "08001"], "EU", EU_CHECKLIST),
    ("IT", "Itália", ["it"], "EUR", ["00118", "20121"], "EU", EU_CHECKLIST),
    ("PT", "Portugal", ["pt"], "EUR", ["1000-001", "4000-001"], "EU", EU_CHECKLIST),
    ("NL", "Países Baixos", ["nl"], "EUR", ["1012 AB"], "EU", EU_CHECKLIST),
    ("BE", "Bélgica", ["nl", "fr"], "EUR", ["1000"], "EU", EU_CHECKLIST),
    ("IE", "Irlanda", ["en"], "EUR", ["D02 X285"], "EU", EU_CHECKLIST),
    ("AT", "Áustria", ["de"], "EUR", ["1010"], "EU", EU_CHECKLIST),
    ("CH", "Suíça", ["de", "fr", "it"], "CHF", ["8001"], "EU-CH", GENERIC),
]

# Chaves de custo/tributo. Valor None = desconhecido até o operador informar (com fonte).
GLOBAL_ASSUMPTIONS = [
    ("gateway_fee_pct", "pct", None, "Taxa percentual do gateway sobre o preço final"),
    ("gateway_fee_fixed", "money", "USD", "Tarifa fixa do gateway por pedido"),
    ("platform_fee_pct", "pct", None, "Taxa da plataforma/loja sobre o preço final"),
    ("fx_spread_pct", "pct", None, "Spread efetivo de conversão (0 se o gateway já embute)"),
    ("loss_provision_pct", "pct", None, "Provisão para devoluções/reembolsos/chargebacks"),
    ("payout_hold_days", "days", None, "Dias de retenção do repasse do gateway"),
    ("cac_usd", "money", "USD", "CAC por pedido para cenário pago base (hipótese)"),
    ("cpc_usd", "money", "USD", "CPC hipotético para cenário pago"),
    ("conversion_rate", "pct", None, "Taxa de conversão hipotética para cenário pago"),
]
MARKET_ASSUMPTIONS = [
    ("collected_tax_rate", "pct", None, "IVA/GST/sales tax embutido no preço e a recolher"),
    ("seller_borne_tax_pct", "pct", None, "Tributos/taxas de importação suportados pelo vendedor (% do preço)"),
]


SUPPORTED_MARKETS = frozenset(m[0] for m in MARKETS)


def seed_markets(db: Session) -> int:
    created = 0
    for code, name, langs, cur, pcs, region, checklist in MARKETS:
        if db.get(Market, code) is None:
            db.add(Market(code=code, name=name, languages=langs, currency=cur, representative_postcodes=pcs,
                          region=region, enabled=True, regulatory_profile={"checklist": checklist},
                          payment_notes="Pagamento antecipado preferencial; não inferir hábitos individuais."))
            created += 1
    existing = {(c.market, c.key) for c in db.query(CostAssumption).all()}
    for key, unit, cur, notes in GLOBAL_ASSUMPTIONS:
        if ("*", key) not in existing:
            db.add(CostAssumption(market="*", key=key, unit=unit, currency=cur, value=None, notes=notes))
    for code, *_ in MARKETS:
        for key, unit, cur, notes in MARKET_ASSUMPTIONS:
            if (code, key) not in existing:
                db.add(CostAssumption(market=code, key=key, unit=unit, currency=cur, value=None, notes=notes))
    db.flush()
    return created
