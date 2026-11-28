# Fontes e integrações (verificadas em 28/11/2026)

| Fonte | Estado no P0 | Método | Verificação |
|---|---|---|---|
| CJdropshipping API v2 | Implementada (consulta). **Não validada ao vivo** — sem credencial real | `getAccessToken`, `listV2`, `product/query`, `freightCalculate` | Docs oficiais lidos em 28/11/2026; contrato em `docs/cj-contract-notes.md`; testes com fixtures que seguem o contrato |
| CJ MCP oficial | Não configurado (exige autorização; possui ferramentas mutáveis) | Allowlist de leitura documentada na Skill | Docs lidos em 28/11/2026 |
| BCB PTAX | Implementada (pública, gratuita, sem chave) | OData `CotacaoMoedaPeriodo`, boletim Fechamento, `cotacaoVenda` | Formato conferido em resposta real da API em 28/11/2026 (consultada pelo navegador do operador; host bloqueado no ambiente de build); teste de contrato `test_fx_bcb.py`. O adaptador em si roda ao vivo na 1ª execução no seu PC |
| Google Trends | CSV (inclui `multiTimeline.csv` nativo) | API alfa exige aprovação → P1 | https://developers.google.com/search/apis/trends |
| Google Ads Keyword Planner | CSV (template `keywords`) | API exige OAuth + developer token → P1 | https://developers.google.com/google-ads/api/docs/keyword-planning/generate-keyword-ideas |
| TikTok Creative Center / CCAPI | CSV (template `ads`) | API sob aprovação → P1 | https://developers.tiktok.com/products/commercial-content-api/ |
| Meta Ads Library | CSV (template `ads`) | API em escopo autorizado → P1 | https://www.facebook.com/ads/library/ |
| AliExpress, BigBuy, vidaXL, Syncee, Avasam, AutoDS | CSV (template `products`) | Sem contratar planos | — |
| Concorrentes/varejistas | CSV (template `competitors`) | Sem scraping | — |

## CJ — detalhes relevantes
- Base `https://developers.cjdropshipping.com/api2.0/v1`, header `CJ-Access-Token`; tokens de 180 dias;
  `getAccessToken` QPS 1 e mesma resposta por 24 h → o adaptador guarda o token só em memória do processo.
- Pontos: base 50.000/dia (reset 00:00 UTC). listV2 = 50, product/query = 10, freightCalculate = 10.
  O adaptador aplica um orçamento local (`CJ_DAILY_POINTS_BUDGET`, padrão 5.000) e respeita `pointsInfo.remaining`.
- Atenção: contas com 30 dias sem transação têm a API desativada (`1600014`) — reativar no painel CJ.
- Lacunas a confirmar ao vivo: forma exata do erro de pontos (HTTP 429/`code 429` vs `16900500`),
  QPS por nível de conta, campos de estoque por armazém.

## Câmbio
Taxa PTAX é **referência**; spread efetivo e tarifas do gateway são hipóteses separadas (`fx_spread_pct`,
`gateway_fee_*`). Fim de semana: usa o último boletim de Fechamento em até 7 dias.
