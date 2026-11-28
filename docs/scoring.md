# Score comercial — `score-v1.0`

Unidade: variante + listing (fornecedor/origem) + mercado de destino. Heurística versionada e explicável;
**não é probabilidade de sucesso**. Pesos editáveis em Configurações (padrão abaixo).

| Dimensão | Peso | Regra v1 | Fonte |
|---|---:|---|---|
| Demanda | 25 | Maior volume de busca mensal estimado (Keyword Planner) do produto no mercado, **sem somar termos**. Percentil se ≥5 produtos comparáveis no mesmo mercado/métrica; senão limiares 0→0, 100→20, 1k→50, 10k→80, 100k→100 | `MarketSignal kp_avg_monthly_searches` |
| Lucratividade | 25 | 70% margem pré-ads (0%→0, 10%→25, 20%→60, 30%→85, 40%→100) + 30% capacidade de pedidos simultâneos (0→0, 1→20, 2→40, 5→70, 10→100) | cenário orgânico |
| Crescimento | 15 | Média 28d vs 28d anteriores na **mesma série** Trends (−50%→0, 0→50, +50%→100). Base zero → nulo ("emergente") | `TrendPoint` |
| Concorrência | 10 | Só avaliada se houver demanda. Rubrica por nº de ofertas: 0→75, 1–2→85, 3–5→60, 6–10→40, >10→20 | `CompetitorOffer` |
| Logística | 10 | 60% prazo total (processamento + máx. transporte: 5d→100, 10→80, 15→40, 25→0) + 20% rastreio + 20% estoque (≥50→100, 1–49→50, 0→0); componentes ausentes saem da média | `ShippingQuote`, `InventorySnapshot` |
| Criativo | 10 | Rubrica de anúncios públicos observados: 0→25, 1–2→50, 3–9→75, ≥10→100 (anúncio ≠ venda) | `AdObservation` |
| Risco | 5 | Risco da categoria definido pelo operador: low→100, medium→50, high→0 (qualidade "assumed") | config `category_risk` |

## Cobertura, confiança e ordenação
- `coverage = Σ pesos disponíveis / Σ pesos`; `score_observado = Σ(peso·nota) / Σ pesos disponíveis`; nulo se nada.
- `confiança = 40%·cobertura + 25%·qualidade + 20%·atualidade + 15%·comparabilidade` (médias ponderadas pelas
  dimensões disponíveis). Qualidade: observed 100, derived 80, estimated 70, assumed 30, missing/demo 0
  (demo conta como observed **apenas** no banco demo). Atualidade: 100 até o TTL, decai a 0 em 3×TTL.
- `score_ajustado = score_observado × confiança / 100`; ordenação desc, nulos no fim, desempate pelo menor
  desembolso antecipado.

## Gates (separados do score)
1. `blocked` — termo restrito no nome/categoria (lista configurável, PT/EN/…, por início de palavra, sem acento)
   ou evidência demo no ambiente real.
2. `not_viable` — margem pré-ads ≤ 0, capital < 1 pedido, produto+frete acima do teto (US$ 8) ou estoque observado 0.
3. `needs_evidence` — falta/vencido: custo do produto, frete, estoque, taxa do gateway, tributo do mercado ou
   demanda; ou confiança < mínimo (70).
4. `below_target` — margem < meta (25%) ou prazo > meta (10 dias).
5. `review_ready` — tudo acima atendido. `approved_for_test` só por decisão humana registrada (não dispara nada).
Custo entre o alvo (US$ 6) e o teto (US$ 8) gera aviso "exceção exige decisão humana".
