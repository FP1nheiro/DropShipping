# Modelo financeiro

Implementação: `backend/app/services/finance.py` (domínio puro, Decimal, moeda explícita).

## Por pedido (moeda de cálculo USD; conversões com taxa datada)
```
tributo_cobrado        = preco_final · r / (1 + r)        (r = collected_tax_rate; IVA embutido no preço)
receita_liquida        = preco_final − tributo_cobrado
custo_variavel_sem_ads = produto + frete + tributos_vendedor + gateway(% · preço + fixo)
                         + plataforma(% · preço) + spread_cambial(% · receita_liquida)
                         + provisao_perdas(% · preço) + outros
contribuicao_pre_ads   = receita_liquida − custo_variavel_sem_ads
contribuicao_pos_ads   = contribuicao_pre_ads − CAC
CAC_equilibrio         = contribuicao_pre_ads                 (None se ≤ 0)
CAC_max_meta           = contribuicao_pre_ads − preço·margem_alvo − fixos_alocados   (None se ≤ 0)
ROAS_equilibrio/meta   = preço / CAC_*                          (receita bruta; None se denominador ≤ 0)
CPA_por_CPC            = CPC / conversão                        (None se conversão ≤ 0)
pedidos_meta           = ceil((meta + fixos + impostos_periodo) / contribuicao_pos_ads_BRL)
```
Sem dupla contagem: o spread cambial é separado do gateway (zere `fx_spread_pct` se o gateway já embute).
Dado obrigatório ausente (preço, produto, frete, tributo, câmbio) → métricas `None` + lista `missing`.
Hipóteses opcionais não informadas (plataforma, spread, provisão) são listadas em "pendências".

## Cenários por oportunidade
- **Orgânico**: CAC de mídia 0 (tempo/produção não monetizados).
- **Pago base / pessimista (CAC ×1,5) / otimista (×0,7)**: somente se o operador informar `cac_usd` ou
  `cpc_usd` + `conversion_rate`. Sem isso, o sistema mostra o CAC máximo e não inventa CAC.
- **Estresse de devoluções**: provisão de perdas ×2 (mínimo 10%).

## Preço sugerido
Mediana dos preços unitários de concorrentes do mercado (preço + frete, ÷ bundle) convertida para a moeda
local (`competitor_median`, qualidade observada). Sem concorrentes: hipótese `custo × markup` (padrão 3×)
limitada à faixa US$ 25–60 (`markup_assumed`, qualidade "assumed").

## Capital de giro
- `capacidade = floor(capital_disponível / desembolso_antecipado_por_pedido)`; com R$ 230 e US$ 6 a 5,50 → 6.
- `project_cash` (via `/scenarios/calculate` com `cash`): saldo diário com pagamento ao fornecedor e anúncios
  antes do repasse, retenção do gateway (`payout_hold_days`, informado pelo operador), reserva de reembolso e
  fixos; retorna pico de necessidade e primeiro dia negativo com alerta.
Lucro contábil ≠ saldo disponível. Nenhum resultado é lucro tributário definitivo.

## Validação
`tests/unit/test_finance.py` reproduz o exemplo sintético da seção 8 (16 / 10 / R$ 55 / 39 pedidos /
R$ 16.500 / R$ 5.400 / 6 pedidos) e cobre prejuízo, ausência de dados, IVA embutido, spread, câmbio cruzado,
arredondamento bancário e rejeição de float.
