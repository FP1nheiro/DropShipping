# Progresso

## 2026-11-28 — sessão 1 (MVP P0)
Ambiente de build: Linux (Ubuntu 24.04), Python 3.13, uv, Node 22, PowerShell 7.6 (instalado só para testar
scripts). Alvo do usuário: Windows (Ryzen 7 5800X, 32 GB) — não testado em Windows real.

Feito:
- Especificação versionada na raiz. Contrato CJ conferido na documentação oficial (28/11/2026).
- Backend completo do P0 (ver `implementation-plan.md`), CLI, scheduler, relatórios, demo isolada.
- Testes backend: `cd backend && uv run pytest -q` → **201 passed** (unit + integração; sem rede externa); `ruff check` limpo.
- `.\scripts\test.ps1 -BackendOnly` e `.\scripts\cli.ps1 providers status` executados com sucesso em pwsh 7 (Linux).
- Fluxo demo ponta a ponta: `demo seed` → `--demo research run --no-discover` → 3 `review_ready`,
  2 `below_target`, 5 `blocked`, 1 `not_viable`, demais `needs_evidence`.

Frontend (Next.js 16 + React 19 + Tailwind 4, tema escuro, PT-BR):
- Telas: Dashboard, Winning Products (filtros/ordenação), detalhe com score por dimensão, finanças,
  simulador e evidências, Country Intelligence, Supplier Finder, Watchlist, Runs & Reports (acompanhamento
  e download MD/CSV), Settings / Data Sources (config, premissas, assistente de importação CSV).
- Banner "MODO DEMONSTRAÇÃO" persistente quando a API está em modo demo.
- `npm run typecheck` limpo · `npm test` → **34 passed** (vitest) · `npm run build` ok ·
  `npm run e2e` → **7 passed** (Playwright/Chromium contra backend demo; `global-setup` garante execução demo
  e recusa rodar contra backend em modo real).
- `.npmrc` usa `legacy-peer-deps=true` (peer ranges ainda desatualizados para React 19.3). Telemetria do Next
  desligada nos scripts (`NEXT_TELEMETRY_DISABLED=1`).

Correções desta etapa:
- Country Intelligence misturava moedas na mediana de preço de concorrentes; agora converte para a moeda do
  mercado com o câmbio importado/BCB e exclui (e conta) ofertas sem câmbio. Frete mediano idem, em USD.
- Uma execução cancelada/vazia passava a ser "a mais recente" e escondia o ranking anterior; agora a UI usa a
  última execução finalizada **com** oportunidades.

Pendências/bloqueios externos:
- CJ: requer `CJ_API_KEY` do operador → integração permanece **não validada ao vivo**.
- BCB PTAX: host bloqueado no ambiente de build; formato conferido via navegador do operador (resposta real EUR 20–27/11/2026) e coberto por teste de contrato.
- Scripts `setup/start/stop.ps1` precisam de execução em Windows real.
- E2E no Windows: requer `uv` (o Playwright sobe o backend com `uv run`) e `npx playwright install chromium` uma vez.

Revisão automática do PR #1 (5 achados, todos confirmados e corrigidos com teste de regressão):
- Cotação CJ ficava na listing por variante, mas a análise usava a listing base → oportunidade sem frete. Agora a
  análise usa a listing que recebeu a cotação, e execuções seguintes reaproveitam variantes conhecidas (sem
  gastar pontos de `/product/query` de novo).
- Frete CJ passa a usar `totalPostageFee` (postagem + impostos/desembaraço/tarifas) em vez de só `logisticPrice`.
- Settings rejeita países sem metadados de mercado (ex.: JP) em vez de falhar no meio da execução.
- Colunas inteiras do CSV rejeitam frações (`1.5`) em vez de importar como `15`; separador de milhar segue aceito.
- Scheduler recarrega `schedule_cron`/`timezone` salvos em Settings a cada 5 min, sem reiniciar o processo.
- Segunda rodada: cotações de frete com quantidade > 1 não entram mais na análise por pedido; a cotação manual
  (`/shipping/quote`) também passa a gravar `totalPostageFee`.
- Terceira rodada: capacidade de caixa desconhecida (sem câmbio USD/BRL) agora é `needs_evidence`, nunca
  `review_ready`; `schedule_cron`/`timezone` inválidos são recusados ao salvar; checagem de orçamento CJ +
  envio serializados por processo (entre processos, ver nona rodada).
- Quarta rodada: preço sugerido por mediana ignora ofertas de concorrente vencidas (TTL `competitors_hours`) e
  converte ofertas `includes_tax=false` para preço bruto com o `collected_tax_rate` do mercado (sem tributo
  conhecido, a oferta é ignorada e o motivo aparece em "faltando").
- Quinta rodada: câmbio coletado há mais que `ttl.fx_hours` não entra na análise (vira câmbio ausente →
  capacidade desconhecida → `needs_evidence`); demanda do Keyword Planner além de `ttl.keywords_hours` vira
  `expired`; listing CJ base não gera oportunidade duplicada quando as variantes já existem.
- Sexta rodada: estoque avaliado no armazém da origem cotada (ou soma dos armazéns); idade do estoque, da
  demanda (fim do período do relatório) e do câmbio (data da cotação, sem contar fim de semana) vem da fonte,
  não do momento da importação; taxa fixa em moeda sem câmbio vira dado ausente em vez de erro; o limite de
  produtos por execução só conta produtos que passam no teto de custo.
- Sétima rodada: `gateway_fee_fixed` vazio é dado ausente (`payment_fees` → `needs_evidence`), nunca zero
  implícito; zero explícito continua válido. O alerta do painel cita as duas partes da tarifa.
- Oitava rodada: execução abandonada (queda, `stop.ps1`) não trava mais a pesquisa: antes de aceitar novo
  trabalho (API, scheduler, CLI e na inicialização) um `running` sem lock vivo e um `queued` com mais de 10 min
  viram `failed` com motivo. O lock é renovado a cada commit da execução e liberado na hora se o processo dono
  (mesmo host) não existe mais (no Windows via `OpenProcess`, nunca `os.kill`).
- Nona rodada: orçamento de pontos CJ reservado de forma atômica entre processos (API e scheduler) num razão
  SQLite próprio (`<db>-cjbudget`, `BEGIN IMMEDIATE`), fora da transação longa do pipeline; a reserva é
  conservadora (conta mesmo se a chamada falhar). CAC em moeda sem câmbio vira dado ausente (pré-ads mantido,
  sem 500). Frescor do Trends medido pela data do último ponto da série, não pelo upload.
- Décima rodada: hipótese monetária salva pela API valida a moeda contra o conjunto suportado (moeda inválida
  derrubava a pesquisa inteira ao montar `Money`); hipóteses percentuais não gravam moeda.
- Décima primeira rodada: importação CSV de custos recusa valor negativo (mesma regra da API); tarifa negativa
  viraria crédito e inflaria a margem.
- Décima segunda rodada: `/scenarios/calculate` e o simulador exigem `gateway_pct` e `gateway_fixed`
  explícitos (zero é válido), sem "gateway grátis" implícito; a cotação manual CJ escolhe o armazém com estoque
  (mesma regra do pipeline, `catalog.stocked_origin`) e aceita `origin_country` do operador.
- Décima terceira rodada: score de criativo só conta anúncios do mercado-alvo; teto de custo e ordem de
  cotação comparam o custo em USD (câmbio vigente), não o preço nominal; `/scenarios/calculate` recusa
  valores monetários negativos.
- Décima quarta rodada: importações recusam mercado fora do catálogo `markets` (sinal que nunca seria analisado),
  prazos de frete negativos e ofertas de concorrente sem `includes_tax` explícito (ofertas legadas sem esse campo
  ficam fora da mediana); a renovação de câmbio usa a mesma idade de `load_fx` (data da cotação), então uma taxa
  antiga importada hoje não bloqueia mais o BCB.
- Décima quinta rodada: `/scenarios/calculate` e `/markets` aplicam `ttl.fx_hours` ao câmbio (taxa vencida vira
  câmbio ausente; o simulador aceita `fx_overrides` explícitos).
- Décima sexta rodada: moedas do simulador (inclusive `fx_overrides`) validadas por ISO 4217 → 422; projeção de
  caixa recusa valores monetários negativos e `refund_reserve_pct` fora de 0–1; horário de fonte no futuro é
  recusado na importação e tratado como idade desconhecida (vencido) na análise, nunca como "fresco".
- Décima sétima rodada: observação de anúncio é única por (produto, plataforma, ID/URL, mercado), não só por
  ID; migration `0002_ad_obs_identity` recria a tabela preservando as linhas (com teste de ida e volta e teste
  de que os modelos batem com as migrations).
- Décima oitava rodada: `shipping_price` de concorrente é obrigatório (0 = grátis explícito); oferta legada sem
  frete fica fora da mediana do preço sugerido, com motivo em `missing`.
- Décima nona rodada: gate exige margem pré-ads calculável para `review_ready` (sem ela → `needs_evidence`);
  prioridade de cotação conta só demanda nos mercados pedidos na execução (`pipeline.demand_markets`).
- Vigésima rodada: o maior termo do Keyword Planner é escolhido entre os relatórios vigentes; um relatório antigo
  de volume maior não faz a demanda vigente parecer vencida.
