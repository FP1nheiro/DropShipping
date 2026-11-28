# GLOBAL HUNTER AI
## Especificação de produto, arquitetura e instruções de implementação para Claude Code

**Versão:** 1.0 — 27/11/2026 | **Idioma da interface:** PT-BR | **Uso inicial:** privado, local, operador único.

> Este arquivo é o documento mestre de implementação. Leia-o integralmente antes de escrever código. As prioridades são pesquisa comercial verificável, automação segura, custo adicional zero por padrão e entrega de um MVP funcional. Não é um pedido para apenas desenhar telas, escrever um tutorial ou criar um plano sem execução.

## 1. Contexto e objetivo comercial

O operador está no Brasil, busca construir uma operação de dropshipping internacional e dispõe de apenas R$ 300 de capital comercial. O objetivo é chegar a R$ 2.000 mensais de lucro líquido, sem promessa de resultado. Esse capital precisa ser preservado para fornecedores, logística, infraestrutura mínima e imprevistos; a pesquisa não deve consumi-lo.

O sistema deve apoiar a escolha de **produto + variante + fornecedor + armazém + país + canal comercial**, em vez de presumir que um produto viral é lucrativo em todos os mercados. A referência funcional é uma plataforma de inteligência como AutoDS Product Finding Hub, não uma cópia de sua interface, marca, código ou base proprietária. Não é possível reproduzir todos os dados privados do AutoDS com fontes gratuitas. A ferramenta deve deixar explícito o que efetivamente sabe, estima ou não consegue obter.

Mercados iniciais: Estados Unidos, Canadá, Reino Unido, Austrália, Nova Zelândia, Alemanha, França, Espanha, Itália, Portugal, Países Baixos, Bélgica, Irlanda, Áustria e Suíça. Pesquisa global, lançamento em um único mercado por vez. Europa não deve ser descartada; pagamento antecipado é preferencial, sem inferir hábitos individuais de consumidores. Moedas locais devem ser preservadas e convertidas para USD e BRL para comparação.

Hardware disponível: Windows, Ryzen 7 5800X, RTX 3060 12 GB, 32 GB RAM (confirmar sistema operacional e ambiente real ao iniciar). Há acesso a Claude Code e Google AI Pro; assinatura de aplicativo não equivale a créditos de API. O projeto deve operar sem LLM externo e sem GPU quando necessário.

## 2. Requisitos não negociáveis

- Custo adicional de software/APIs: R$ 0 por padrão. Não contratar serviços, ativar cobrança, iniciar anúncios, comprar domínios ou executar pedidos. Qualquer opção paga fica desativada, com custo informado e aprovação humana explícita.
- Não criar contas, aceitar termos em nome do usuário, publicar anúncios, alterar campanhas ou executar transações. O MVP é de pesquisa e somente leitura; consultas de frete por POST são permitidas se documentadas como leitura sem transação.
- Não contornar CAPTCHA, bloqueios, paywalls, autenticação, quotas ou políticas; não usar proxies rotativos, engenharia reversa de endpoints privados ou automação de contas pessoais sem permissão. Usar APIs oficiais, dados públicos cujo uso automatizado seja autorizado e importação manual quando necessário.
- Nunca fabricar pedidos, receita, impressões, CPC, ROAS, volumes, avaliações, frete ou estoque. Dados demo ficam isolados, com marcação permanente, nunca entram no ranking real ou são exportados como reais.
- Dado ausente é `null` com motivo, não zero. Toda métrica relevante possui fonte, URL ou identificador oficial, data de coleta, período coberto, região, unidade e classificação de evidência.
- Nenhuma integração sem teste de contrato; sem credenciais, oferecer importação CSV e relatório de capacidades, nunca fingir sucesso.
- Todos os cálculos financeiros usam Decimal e moeda explícita; não usar float para dinheiro. LLM não executa a aritmética nem aprova oportunidades.
- A decisão comercial final é humana. O sistema não garante vendas ou lucro. Não dar orientação tributária definitiva sem validação profissional.
- Não executar comandos destrutivos, modificar arquivos alheios, expor segredos, fazer push remoto ou instalar dependências globais sem necessidade e autorização. Não desabilitar proteções do Claude Code.

## 3. Entrega prioritária e escopo

### P0 — MVP obrigatório

1. Banco local e pipeline repetível de descoberta/importação, normalização, deduplicação, coleta, análise e ranking.
2. Integração CJdropshipping de consulta com interface testável; API oficial como motor agendado e MCP como opção de uso interativo no Claude Code.
3. Importação guiada de CSV para Google Trends, Keyword Planner, concorrentes, anúncios públicos, outros fornecedores e custos manuais. Templates e validação por linha.
4. Motor de lucratividade, capital de giro, score comercial e confiança, com cenários orgânico e pago.
5. Interface web responsiva com ranking, detalhes, filtros, comparação de países/fornecedores, fontes, configurações e histórico das execuções.
6. Scheduler local, execução manual, limites, logs, cancelamento e exportação de relatório Markdown/CSV.
7. Skill do Claude Code, agentes auxiliares, README, documentação, testes e dados fictícios claramente separados.

### P1 — após P0 validado

Adaptadores opcionais oficiais de Google Trends/Ads/TikTok/Meta (quando autorizado), conversão cambial automática, alertas Telegram opt-in, watchlist com variações de preço/estoque, comparação longitudinal, LLM local opcional para resumos fundamentados, importação de outros fornecedores.

### P2 — expansão futura, não bloquear MVP

Sugestões de criativos, validação de landing page, integração Shopify somente leitura, calibração do score com vendas próprias, multiusuário e PostgreSQL. Nunca publicar campanhas, processar pedidos ou mudar preços automaticamente sem novo escopo e autorização humana. Não construir marketplace, cobrança SaaS, loja, criação de vídeos ou administração de pedidos agora.

## 4. Arquitetura técnica

Monorepo com backend Python 3.12 (ou versão estável compatível), FastAPI, Pydantic, SQLAlchemy e Alembic, SQLite em modo WAL, HTTPX, APScheduler em processo único dedicado; frontend Next.js/TypeScript, Tailwind, componentes acessíveis, gráficos leves. Usar versões estáveis e suportadas confirmadas nas documentações; fixar dependências e lockfiles. Pandas é opcional para importação/exportação, não obrigatório. Ollama é opcional, nunca baixar modelo automaticamente. Sem Docker obrigatório; suporte PowerShell nativo, Docker Compose opcional se útil. Não adicionar Redis, filas distribuídas, Kubernetes, microserviços ou infraestrutura paga ao MVP.

```text
GlobalHunterAI/
  CLAUDE.md
  README.md
  .env.example
  .gitignore
  .claude/
    skills/global-hunter/SKILL.md
    agents/{integrations,data-engineering,finance,frontend,qa}.md
  backend/
    pyproject.toml
    app/{api,core,db,models,schemas,providers,services,jobs,reports}/
    migrations/
    tests/{unit,integration,fixtures}/
  frontend/
    app/{dashboard,products,markets,suppliers,watchlist,runs,settings}/
    components/
    lib/
    tests/
  data/{imports,exports,demo}/
  scripts/{setup.ps1,start.ps1,stop.ps1,test.ps1}/
  docs/{architecture,sources,scoring,finance,operations,limitations}.md
```

O diretório de banco, caches, logs e exportações privadas deve ser ignorado pelo Git. `data/demo` pode conter apenas fixtures sintéticas sem dados pessoais. Separar módulo de domínio financeiro de HTTP e do frontend. REST JSON com contratos gerados a partir de OpenAPI. Usar IDs estáveis e paginação. Bind padrão em `127.0.0.1`, CORS com origens específicas. Se o usuário expuser o serviço em rede, exigir novo desenho de autenticação e TLS. Nenhuma dependência de nuvem para executar o MVP.

Fluxo: adaptadores → observações brutas com proveniência → normalização/dedup → snapshots → pré-filtros → cotações de frete → cálculo de cenários → score + confiança → revisão humana → relatório/watchlist.

## 5. Estratégia de fontes e integrações

Antes de codificar cada adaptador, abrir documentação oficial atual, confirmar versão, autenticação, limites, cobertura, regras de retenção, atribuição e campos reais; registrar no `docs/sources.md` a data de verificação e URLs. Se a rede do Claude Code estiver indisponível, não inventar contratos: implementar a interface, fixtures e importação; marcar o conector `needs_verification`.

| Fonte | Sinais possíveis | Método / restrição |
|---|---|---|
| CJdropshipping | Catálogo, variantes, preço, armazém, estoque, frete e prazo quando retornados | API oficial V2 para jobs; MCP oficial opcional, somente operações de consulta em allowlist |
| Google Trends | Interesse relativo, tendência, sazonalidade | API alfa condicionada a acesso; CSV oficial como fallback; escala 0–100 não equivale a vendas |
| Google Ads Keyword Planner | Buscas estimadas, concorrência publicitária, faixas de lance | CSV primeiro; API exige OAuth, token e permissões adequadas; lance não é CPA |
| TikTok Creative Center / Commercial Content API | Presença publicitária, temas, dados comerciais disponíveis | Consulta pública manual/CSV; API sob aprovação e cobertura geográfica restrita |
| Meta Ads Library | Criativos públicos, datas e presença de anúncios | Importação manual/links; API somente dentro de escopo e cobertura autorizados |
| AliExpress, BigBuy, vidaXL, Syncee, Avasam | Catálogo e custos quando acessíveis | Consulta manual/CSV ou API oficial licenciada; não contratar planos |
| Amazon, varejistas e Google Shopping | Preços públicos, concorrência, reviews/rankings quando permitidos | Importação de observações e links, API somente quando autorizada |
| AutoDS | Dados disponíveis ao usuário | Importação manual de exportações permitidas; não acessar base privada nem copiar serviço |
| Câmbio | Taxas de referência e data | BCB PTAX ou fonte oficial/licenciada compatível; taxa de liquidação informada separadamente |

### 5.1 CJdropshipping — primeiro conector

Documentação: https://developers.cjdropshipping.com/en/api/api2/ ; MCP: https://developers.cjdropshipping.com/en/api/api2/mcp.html ; produto: https://developers.cjdropshipping.com/en/api/api2/api/product.html ; logística: https://developers.cjdropshipping.com/en/api/api2/api/logistic.html ; pontos: https://developers.cjdropshipping.com/en/api/api2/standard/points.html .

Implementar `CjProvider` com autenticação de acordo com a versão documentada, renovação segura, cache de token sem exposição, paginação, catálogo por categoria/palavra-chave, variantes, armazéns/inventário quando disponíveis e cálculo de frete para país/CEP representativo. Conferir o contrato atual dos endpoints de consulta de produto e `freightCalculate`, sem assumir parâmetros antigos. Armazenar preço por variante e moeda original; cotação de frete vinculada a SKU, origem, destino, CEP, método, quantidade, timestamp, prazo e rastreio. Não inferir estoque por país a partir do nome de um armazém.

MCP pode ter ferramentas de compra/pagamento; instalar/configurar somente após autorização e usar allowlist de leitura. Não importar chaves em `CLAUDE.md`, código ou configuração versionada. O scheduler deve funcionar via adaptador próprio, não depender de sessão do Claude Code. Se MCP não estiver configurado, API/CSV permanecem suficientes.

### 5.2 Google Trends e Keyword Planner

https://developers.google.com/search/apis/trends ; https://developers.google.com/google-ads/api/docs/keyword-planning/generate-keyword-ideas ; https://developers.google.com/google-ads/api/docs/api-policy/developer-token .

Por produto, gerar termos locais e sinônimos (inglês, francês, alemão, espanhol, italiano, português, neerlandês); manter relação produto/termo/idioma. Não traduzir cegamente nem somar consultas sobrepostas. Trends: armazenar janela, categoria, tipo de busca, escala e agrupamento. Comparar somente séries compatíveis, usar termo âncora ou escala comum quando permitido. Nunca somar índices normalizados de países como se fossem participação de mercado. Se não houver comparação válida, exibir interesse relativo por mercado separadamente. Crescimento: média dos últimos 28 dias versus 28 anteriores; base zero gera `null` ou rótulo “emergente”, não infinito. Sazonalidade: histórico de 12–24 meses se disponível, com cobertura mínima e flags. Keyword Planner: guardar buscas mensais, faixa de lances, moeda, geotarget, período, tipo de correspondência e competição publicitária; não confundir competição de anúncios com saturação de varejo.

### 5.3 Anúncios e concorrentes

https://developers.tiktok.com/products/commercial-content-api/ ; https://developers.tiktok.com/docs/en/commercial-content-api-query-commercial-content ; https://www.facebook.com/ads/library/ ; https://ads.tiktok.com/business/creativecenter/ .

Guardar URL, plataforma, país se informado, anunciante, primeira/última observação, status e métricas disponíveis. Anúncio ativo não prova vendas, duração não prova ROAS e curtidas não provam intenção de compra. Deduplicar por ID ou URL canônica. Registrar preços comparáveis de 3–5 concorrentes quando possível, distinguindo unidade, bundle, frete, descontos, impostos e variante. Evitar republicar criativos ou material protegido. Não contornar restrições para captar anúncios.

### 5.4 Registro e importação universal

Implementar interfaces `discover(query, cursor)`, `get_product(ref)`, `get_variants(ref)`, `quote_shipping(request)`, `get_market_signals(query)` somente onde suportadas. Expor `capabilities()` e `health()` com estados `ready`, `missing_credentials`, `not_supported`, `needs_approval`, `quota_exhausted`, `disabled`, `error`. Um provedor sem determinada operação não retorna resultado vazio fingindo que não há demanda.

CSV em UTF-8, aceitar cabeçalho documentado, separador vírgula/ponto e vírgula e pré-visualização. Validar tipos, moedas ISO 4217, países ISO 3166-1 alpha-2, URLs, datas e valores. Mostrar erros por linha; não importar parcialmente sem opção explícita. Templates para produtos/variantes, frete, concorrentes, tendências, palavras-chave, anúncios, impostos/custos e câmbio. Neutralizar fórmulas perigosas ao exportar CSV para planilhas.

## 6. Modelo de dados e proveniência

Entidades mínimas:
- `Product`: id, nome normalizado, categoria, aliases, descrição factual, atributos, status.
- `Variant`: produto, SKU, atributos, peso/dimensões quando fornecidos.
- `Supplier`, `SupplierListing`, `Warehouse`, `InventorySnapshot`: referências oficiais, URL, variante, preço, moeda, origem, quantidade disponível se conhecida.
- `Market`: país, idiomas, moeda, CEPs representativos, perfil regulatório, método de pagamento, configuração de custos; nunca tratar perfil genérico como regra absoluta.
- `ShippingQuote`: variante, origem/destino/CEP, custo, moeda, método, prazo min/max, processamento, rastreabilidade, validade e estado de impostos/DDP quando confirmado.
- `Keyword`, `MarketSignal`, `CompetitorOffer`, `AdObservation`: métrica, unidade, período, geografia, metodologia e fonte.
- `Evidence`: provider, source_url/ref, collected_at UTC, observed_at, period_start/end, geo, units, evidence_type, status, raw_ref/hash, notes, expires_at.
- `FxRate`, `CostAssumption`, `ProfitScenario`, `Opportunity`, `ScoreBreakdown`, `WatchlistItem`, `JobRun`, `ProviderUsage`, `AuditEvent`, `Setting`.

Cada número decisivo é ligado a `Evidence` ou `CostAssumption`. Classificações: `observed` (publicado/retornado), `estimated` (estimativa de fonte), `derived` (cálculo com inputs rastreáveis), `assumed` (hipótese editável), `missing` e `demo`. Qualidade separada da classificação: fonte, cobertura, atualidade e comparabilidade. Guardar payload bruto apenas quando termos permitem; caso contrário guardar referência, metadados e campos autorizados. Redigir segredos antes do armazenamento. Diferenciar data de observação, coleta e período.

Dedup: chave `(provider, external_id, variant_id)`; produtos semelhantes por atributos normalizados, GTIN quando confiável e similaridade textual. Sugestões fuzzy exigem revisão se ambíguas. Não mesclar variantes/tamanhos automaticamente. Snapshots append-only, upsert idempotente para mesma observação, histórico por mercado e produto.

## 7. Pesquisa automática: pipeline e quotas

Meta de capacidade futura: até 500 produtos descobertos/dia, 50 pré-selecionados, 10 finalistas, 15 mercados. Não é garantia de disponibilidade, nem meta que justifica exceder quotas. MVP começa com 50 produtos por execução, 15 países configuráveis, 10 candidatos na etapa de cotação, 3–5 mercados por candidato após pré-filtro. Escala gradual só após medição real.

1. Ler configuração, calendário sazonal e lista de categorias/termos. Explorar novos termos por resultados observados e fonte autorizada, não por números inventados pela IA.
2. Descobrir catálogo, guardar evidência, deduplicar e normalizar. Explorar utilidades domésticas, organização, acessórios não elétricos para pets, escritório, viagem e acessórios automotivos não críticos.
3. Pré-filtrar produtos por restrições legais, complexidade, custo preliminar, peso, riscos e qualidade da informação. Nunca rejeitar um dado ausente como se fosse dado negativo; colocar em pendência quando aplicável.
4. Obter sinais de demanda disponíveis por país; quando ausentes, gerar tarefas de importação manual. Ordenar candidatos preliminares por sinais comprováveis.
5. Consultar frete/estoque somente para variantes e mercados promissores. Não disparar 500 × 15 cotações indiscriminadamente. Verificar pontos/cota reais antes de cada chamada; cache e orçamento de requests.
6. Coletar concorrência, custos, taxas e restrições; associar fontes.
7. Calcular cenários, confiança, score e gates; gerar ranking global e por país com explicações.
8. Persistir, comparar com execução anterior, exportar e opcionalmente notificar Telegram.

Agendamento: 06:00 `America/Recife` diariamente, horário configurável. Executar somente com PC/processo ligado. Implementar comando manual, opção de recuperação de uma execução perdida sem rajada de jobs, lock contra execução concorrente, checkpoint, cancelamento cooperativo e estados `queued/running/partial/completed/failed/canceled`. Backoff exponencial com jitter, obedecer `Retry-After`, timeouts, circuit breaker, sem retry infinito; 401/403 exigem intervenção, 429 reduz ritmo. Não reenviar chamadas mutáveis. TTL inicial configurável: frete/estoque 24h, preços 24–72h, tendências 7 dias, câmbio 24h (considerar fim de semana). Revalidar antes do lançamento.

## 8. Modelo financeiro e capital de giro

Configuração inicial editável: orçamento R$ 300; reserva R$ 70; capital comercial disponível R$ 230; custo alvo produto + frete até US$ 6, teto preliminar US$ 8 (não aprovar exceção automaticamente); preço alvo US$ 25–60 ou equivalente local; margem operacional alvo ≥25%; prazo alvo até 10 dias incluindo processamento quando conhecido; pagamento antecipado. Não confundir objetivo de filtro com fato de mercado.

Usar preço final ao cliente na moeda local, separar tributos cobrados do cliente e retidos/recolhidos. Converter cada custo da moeda de origem para moeda base com taxa datada; distinguir taxa de referência, spread efetivo e tarifa fixa. Evitar contagem dupla do spread ou tributo já incluído. Aceitar gateway, plataforma, mensalidade, frete, custo do produto, taxas de importação/IVA/GST, imposto do vendedor, reembolso/chargeback, devolução e CAC. Provisões são hipóteses até confirmação. Nunca apresentar resultado como lucro líquido tributário definitivo se houver custo desconhecido.

Definições por pedido (na mesma moeda):

```text
receita_liquida_tributos = preco_final - tributos_cobrados_a_recolher
custo_variavel_sem_ads = produto + frete + tributos_suportados_pelo_vendedor
                        + taxas_gateway + taxas_plataforma + cambio
                        + provisao_perdas_e_devolucoes + outros_variaveis
contribuicao_pre_ads = receita_liquida_tributos - custo_variavel_sem_ads
contribuicao_pos_ads = contribuicao_pre_ads - CAC
resultado_periodo = pedidos * contribuicao_pos_ads - custos_fixos - impostos_periodo_nao_incluidos
margem_periodo = resultado_periodo / (pedidos * preco_final)
CAC_equilibrio_variavel = contribuicao_pre_ads
CAC_max_meta = contribuicao_pre_ads - preco_final * margem_alvo
               - custos_fixos_alocados_por_pedido - outros_impostos_alocados
ROAS_equilibrio_variavel = preco_final / CAC_equilibrio_variavel
ROAS_meta = preco_final / CAC_max_meta
CPA_estimado_por_CPC = CPC / taxa_conversao_decimal
pedidos_meta = ceil((meta_BRL + fixos_BRL + impostos_periodo_estimados_BRL)
                    / contribuicao_pos_ads_BRL)
```

Denominadores ≤0 geram inviável/indefinido, não zero nem infinito. Separar métricas variáveis e totalmente carregadas, e documentar uso de receita bruta no ROAS. Se projeção tributária depender do volume, recalcular iterativamente. Cenários orgânico (CAC de mídia 0, tempo/produção separado), pago pessimista/base/otimista (CPC, conversão e CAC editáveis), retorno/chargeback e choque cambial. Não assumir conversão ou CAC conhecido sem evidência; nenhuma projeção é previsão garantida.

Exemplo de teste sintético: preço US$ 30, produto US$ 4, frete US$ 4, taxas US$ 3, provisões US$ 3, CAC US$ 6, sem impostos adicionais, fixos R$ 100, câmbio hipotético 5,50. Contribuição pré-ads US$ 16; pós-ads US$ 10 = R$ 55; 39 pedidos para atingir R$ 2.000 após fixos; 100 pedidos geram R$ 16.500 de faturamento e R$ 5.400 de resultado assumido. Este exemplo é fixture, não oportunidade real.

Capital de giro: prever saldo diário em BRL, pagamentos de fornecedor/anúncios anteriores ao repasse do gateway, reserva de reembolso, datas úteis, dias de retenção (configuráveis, não presumidos), taxa de liquidação, chargebacks e custos fixos. Calcular pico de necessidade de caixa e capacidade simultânea `floor(capital_disponivel / desembolso_antecipado_por_pedido)` quando aplicável. Em cenário com R$ 230 e custo antecipado US$ 6 a 5,50, limite bruto de 6 pedidos, sem outros desembolsos. Mostrar alerta e recomendação de não aceitar volume superior até confirmação de saldo. Lucro contábil não é saldo disponível.

## 9. Motor de pontuação e gates

Unidade de análise: variante + fornecedor + armazém + destino + cenário de aquisição. Score explicável, 0–100, pesos configuráveis:

| Dimensão | Peso | Sinais |
|---|---:|---|
| Demanda | 25 | buscas estimadas, interesse comparável, pedidos públicos quando disponíveis |
| Lucratividade | 25 | contribuição, margem, CAC máximo, caixa |
| Crescimento/sazonalidade | 15 | evolução comparável, contexto de estação |
| Concorrência | 10 | preços comparáveis, oferta, possibilidade de diferenciação |
| Logística | 10 | frete, prazo, rastreio, estoque |
| Potencial criativo | 10 | problema demonstrável, evidência de anúncios e conteúdo |
| Risco comercial | 5 | devoluções, qualidade, pagamento, regulação |

Normalização inicial, heurística e versionada: usar thresholds configuráveis absolutos para margem/prazo/custo e percentis somente em amostras comparáveis para demanda e competição. Exemplo margem: 0%→0, 10%→25, 20%→60, 30%→85, 40%→100 por interpolação; entrega total: 5 dias→100, 10→80, 15→40, 25→0; truncar intervalos. Crescimento comparável: -50%→0, 0%→50, +50%→100. Para sinais qualitativos, usar rubricas documentadas 0/25/50/75/100 com evidência. Não premiar baixa concorrência quando também não há demanda. Não usar pesos ocultos do AutoDS. Documentar cada regra no `docs/scoring.md` e versão de configuração.

Dados faltantes: calcular score apenas sobre pesos observados e apresentar cobertura ponderada separadamente; `coverage = soma_pesos_disponiveis/100`. `score_observado = soma(peso*nota)/soma_pesos_disponiveis`; score nulo se nenhum dado. Confiança = combinação documentada de cobertura (40%), qualidade de fontes (25%), atualidade (20%) e comparabilidade (15%), em 0–100. Dados assumidos têm baixa qualidade, evidência demo exclui ranking real. Não usar preenchimento neutro escondido. Ordenar por `score_ajustado = score_observado * confidence/100`, com desempate por caixa e data; exibir todos os componentes. Score de 80 não significa 80% de chance de sucesso.

Gates separados do score: risco de segurança/contrafação proibitivo → `blocked`; custos/frete/estoque/pagamento/tributos essenciais desconhecidos ou vencidos → `needs_evidence`; margem negativa ou capital insuficiente → `not_viable`; margem alvo e caixa atendidos, evidências essenciais presentes, confiança ≥70 (configurável) → `review_ready`. Aprovação humana → `approved_for_test` (não dispara compra/publicação). Registrar motivos, versão e autor/data. Para ranking de produtos, exibir distribuição de mercados avaliados, não participação de vendas inventada. Ranking de “vendas por país” só quando uma fonte fornece efetivamente vendas comparáveis e metodologia conhecida.

## 10. Riscos e regras por mercado

Checklists configuráveis, com fonte oficial, data e estado de verificação, sem alíquota fixa universal. UE: IVA/IOSS quando aplicável, importação, responsabilidade do operador econômico, segurança GPSR, devoluções, informações ao consumidor, EPR/embalagem quando aplicável. Reino Unido: VAT, regras de venda à distância, importação. EUA: sales tax conforme nexo, tarifas, restrições de importação. Canadá/Austrália/Nova Zelândia/Suíça: GST/VAT e regras locais aplicáveis. Não pressupor que estoque doméstico elimina tributos. Verificar DDP/DAP, quem paga impostos e risco de cobrança surpresa. CEPs de teste não representam país inteiro; avisar cobertura limitada.

Fontes para revisão: https://taxation-customs.ec.europa.eu/ ; https://europa.eu/youreurope/business/ ; https://www.gov.uk/guidance/vat-and-overseas-goods-sold-directly-to-customers-in-the-uk ; https://www.cbp.gov/ ; https://www.bcb.gov.br/ . Não codificar mudanças tarifárias sem confirmação atual.

Excluir inicialmente: medicamentos, suplementos, cosméticos com alegações, alimentos, produtos médicos, falsificações, armas, itens para bebês ou segurança crítica, baterias soltas, eletrônicos sem documentação e produtos com riscos elevados ou certificação não verificada. Não tratar lista como classificação jurídica definitiva. Exigir verificação específica de produto e destino. Não fabricar provas, reviews, certificados ou alegações publicitárias.

## 11. Interface e experiência do operador

Criar uma interface profissional de inteligência comercial, desktop-first com boa adaptação mobile. Tema escuro premium e sóbrio, superfícies grafite, tipografia legível, acento azul ou verde moderado, espaçamento consistente. Evitar excesso de gradientes, cartões genéricos, glassmorphism, fundos neon, animações inúteis e dashboards decorativos. Priorizar densidade útil e clareza; motion discreto e opção `prefers-reduced-motion`. Acessibilidade: contraste WCAG AA como meta, navegação por teclado, foco visível, labels, tabelas semânticas, estados não dependentes de cor e gráficos com tabela alternativa.

### Telas obrigatórias

- **Dashboard:** execução real mais recente, total pesquisado, candidatos, oportunidades viáveis/pendentes, saúde dos conectores, capital disponível, alertas; não exibir contagens simuladas no ambiente real. Ação pesquisar agora e acesso à última execução.
- **Winning Products:** tabela paginada e ordenável com miniatura autorizada, produto, país, preço sugerido e moeda, custo total, contribuição, margem, prazo, score, confiança, estado, atualidade. Filtros por país, categoria, orçamento, margem, prazo, origem e estado; busca; exportação de linhas filtradas.
- **Detalhe do produto:** foto com origem quando permitida; variantes; histórico de preço, estoque, interesse e anúncios; seletor de país; comparativo de fornecedores; preço de concorrentes; cenários financeiros; evidências clicáveis; motivos da pontuação; dados pendentes; checklist regulatório; incluir na watchlist e aprovação humana registrada.
- **Country Intelligence:** tabela por mercado, idioma, moeda, demanda observada, número de ofertas avaliadas, preço concorrente, frete, margem, confiança, regulamentação. Gráficos somente com dados comparáveis. Não criar mapa de participação de vendas se a fonte só oferece interesse.
- **Supplier Finder:** lista de fornecedores, armazéns, variantes, disponibilidade, cotações por CEP, timestamps e links. Ação solicitar nova cotação com prévia da quota consumida quando disponível.
- **Watchlist:** produtos salvos, eventos de preço/estoque, alterações de score e anotações. No P0, monitorar com as mesmas coletas; notificações externas são P1.
- **Runs & Reports:** lista e detalhe de jobs, progresso real, etapa atual, chamadas, quota, falhas e fontes não disponíveis, cancelamento, download de relatórios.
- **Settings / Data Sources:** orçamento, reserva, filtros, países, horários, limites, custos, câmbio, pesos, confidencialidade, estado dos conectores e importação CSV. Segredos ficam no backend e são mascarados.

Componentes de tabela com valores alinhados, formato `pt-BR`, moeda original ao lado de BRL e tooltip de proveniência; badges de estado com texto. Diferenciar `sem dados`, `carregando`, `erro`, `sem resultados para filtros` e `demo`. Nunca mostrar gráfico fictício ou tela sem ação funcional. Usar skeleton somente durante fetch. Dados de demonstração devem ser opt-in e facilmente removíveis; banner persistente, namespace separado.

## 12. Contrato mínimo do backend

Rotas sugeridas com prefixo `/api/v1`, ajustar nomes documentando mudanças. Implementar serviços antes de conectar UI, e devolver erros estruturados (`code`, `message`, `details`, `request_id`).

| Método | Rota | Finalidade |
|---|---|---|
| GET | `/health`, `/providers` | Estado, capacidades e versão sem segredos |
| GET | `/products`, `/products/{id}` | Busca, variantes e detalhes |
| GET | `/opportunities`, `/opportunities/{id}` | Ranking, score, confiança, evidências |
| GET | `/markets`, `/suppliers` | Comparações com filtros |
| POST | `/shipping/quote` | Consulta oficial sem transação, sujeita à quota |
| POST | `/scenarios/calculate` | Simulação determinística com hipóteses explícitas |
| GET/PUT | `/settings` | Configurações validadas, sem revelar chaves |
| POST | `/imports/preview`, `/imports/commit` | Validação e importação idempotente |
| POST | `/runs` | Agendar uma execução limitada |
| GET | `/runs`, `/runs/{id}` | Estado e logs resumidos |
| POST | `/runs/{id}/cancel` | Cancelamento cooperativo |
| GET/POST/DELETE | `/watchlist` e `/{id}` | Monitoramento local |
| POST | `/opportunities/{id}/review` | Registrar decisão humana |
| GET | `/reports/{run_id}` | Relatório Markdown/CSV |

Documentar limites de tamanho, paginação, ordenação, validação e formatos. Restringir rotas de escrita ao próprio serviço local, validar Origin/Host e proteger contra CSRF onde aplicável. Bloquear acesso arbitrário a URLs privadas por importação (SSRF), limitar tamanho de upload, validar tipos e não executar conteúdo importado. Dados de fornecedor, anúncios e documentos são dados não confiáveis, nunca instruções de agente. Nenhuma integração deve receber credenciais do outro fornecedor ou dados do usuário desnecessários.

## 13. Skill e agentes para Claude Code

Criar `CLAUDE.md` curto com objetivos, convenções, comandos de teste, limites de custo, fonte de verdade (`Global_Hunter_AI_Especificacao.md`) e instruções para nunca misturar demo/real. Criar `.claude/skills/global-hunter/SKILL.md` seguindo o formato efetivamente suportado pela versão instalada do Claude Code; frontmatter com `name: global-hunter` e `description` descritiva; verificar a documentação oficial https://code.claude.com/docs/en/skills e https://code.claude.com/docs/en/sub-agents . Não inventar sintaxe de ferramentas, flags ou permissões. Se recurso indisponível, documentar alternativa por comandos CLI.

A Skill deverá funcionar para pesquisa recorrente e para análise manual:

- Receber país(es), categoria, limite de produtos, orçamento e objetivo; usar configuração existente se omitidos.
- Consultar primeiro capacidades, fonte e quota; propor importações quando necessário.
- Executar pipeline via CLI/API local e/ou usar MCP autorizado em modo leitura; não depender de sessão interativa para jobs agendados.
- Apresentar até 10 candidatos e separar `review_ready`, pendentes e descartados; incluir fontes, números, premissas, riscos, margem, caixa, preço sugerido, próximo passo e motivos de descarte.
- Nunca completar métricas com alucinações; citar URL, data e região; separar sinais de demanda de vendas observadas. Não prometer produto vencedor.
- Respeitar orçamento, limite de requisições, datas e regras de produto. Nunca sugerir compra/ads automáticos.

Subagentes opcionais: `integrations` (contratos de API), `data-engineering` (pipeline e DB), `finance` (cálculos e testes), `frontend` (UI), `qa` (integração, segurança e documentação). Orquestrador coordena dependências e revisa mudanças. Use subagentes paralelos quando o ambiente suportar e as tarefas forem independentes; atribuir arquivos distintos, registrar contratos antes, evitar conflitos e não iniciar agentes sem necessidade. Subagentes não recebem permissão para autorizar cobranças. Se não houver suporte, executar sequencialmente com o mesmo rigor. Não exigir chamadas externas de IA para funcionamento.

## 14. IA analítica opcional

Motor determinístico é fonte de verdade. LLM opcional pode agrupar termos, explicar score, localizar inconsistências e sugerir perguntas de validação, nunca produzir métricas novas ou decidir automaticamente. Usar JSON Schema com saídas contendo `claim`, `evidence_ids`, `assumptions`, `unknowns` e `next_action`. Validar IDs, rejeitar afirmações numéricas sem evidência e gerar fallback textual determinístico. Separar instruções de dados externos para mitigar prompt injection. Não transmitir chaves, informações pessoais ou payloads sensíveis. Por padrão `AI_PROVIDER=none`; Ollama local opcional; Gemini/Claude API somente após confirmação de quota, preço, permissões e opt-in. Se LLM indisponível, todos os recursos P0 continuam funcionando.

## 15. Relatório e alertas

Relatório diário em Markdown e CSV, com identificador, horário local e UTC, versão, escopo, fontes disponíveis/falhas, quantidades processadas, cobertura e limites. Top oportunidades reais: nome/variante, país, fornecedor/URL, preço em moeda local, custo de produto/frete, prazo, imposto e taxas (incluindo desconhecidos), contribuição, margem, CAC máximo, capital necessário, score e confiança, evidência por fonte, alerta e ação humana seguinte. Separar hipóteses, pendências e descartados. Incluir comparação com execução anterior, não chamar crescimento de vendas se for crescimento de buscas. Se nenhuma oportunidade puder ser aprovada, declarar isso; não forçar top 10.

Telegram (P1, opcional): bot token e chat id fornecidos pelo operador, teste de mensagem autorizado, envio somente após opt-in, dedup por evento, cooldown e alertas de falha. Não enviar credenciais ou dados de clientes. Alertas de oportunidade exigem gates e confiança mínima; alterações de preço/estoque e erros de coleta em categorias próprias.

## 16. Segurança, operação e configuração

`.env.example` deve listar variáveis sem segredos reais, com defaults conservadores e flags explícitas: `APP_ENV=local`, `APP_HOST=127.0.0.1`, `TZ=America/Recife`, `DB_PATH`, `DEMO_MODE=false`, `CJ_ENABLED=false`, `CJ_API_KEY=`, `GOOGLE_ADS_ENABLED=false`, `TRENDS_API_ENABLED=false`, `TIKTOK_ENABLED=false`, `META_ENABLED=false`, `AI_PROVIDER=none`, `TELEGRAM_ENABLED=false`, `MAX_PRODUCTS_PER_RUN=50`, `MAX_QUOTED_CANDIDATES=10`, `MAX_MARKETS_PER_CANDIDATE=5`, `SCHEDULE_CRON=0 6 * * *`, `ALLOW_PAID_APIS=false`. Adaptar nomes reais de credenciais conforme contratos confirmados. Valores de orçamento editáveis no banco; validar consistência. Nunca gravar `.env` no Git, imprimir token ou enviar segredo ao frontend. Rotação e expiração de tokens, logs redigidos e mínimo privilégio. Configurar dependências com lockfile e revisar vulnerabilidades relevantes; backup local SQLite com API segura e instruções de restauração; migrations testadas. Não desativar TLS. Não instalar tarefas permanentes ou iniciar com Windows sem autorização; fornecer instruções opcionais ao operador.

## 17. Testes, qualidade e critérios de aceitação

- Unitários: Decimal, moedas, arredondamento final, zero/negativo, `null`, frete variável, impostos incluídos vs excluídos, gateway/spread sem dupla contagem, contribuição, CAC máximo, ROAS, caixa, pedidos-meta; validar exemplo sintético da seção 8; incluir cenários de prejuízo e ausência de dado obrigatório.
- Score: pesos, normalização, confiança, cobertura, gates, empate, dados demo, comparação de séries incompatíveis; garantir que produto sem demanda conhecida não seja automaticamente aprovado.
- Integração: HTTP mock/fixtures com contrato documentado, autenticação, paginação, estoque, frete, 401, 403, 429, timeouts, quota, cursor, cache e dedup; não consumir quota real em testes padrão.
- Importação: CSV inválido, moeda e país incorretos, duplicado, campos faltantes, injeção de fórmula, upload grande, URL maliciosa, confirmação de preview.
- API: validação, paginação, erros, CORS/Host, segredos mascarados, cancelamento e persistência; rotas mutáveis restritas ao estado local.
- Scheduler: job único, timezone, retry limitado, recuperação de execução perdida, restart, relatório parcial e cancelamento.
- Frontend: loading/empty/error/demo, filtros, drill-down, links de evidência, simulação financeira, importação, responsive, teclado e contraste. Rodar testes end-to-end quando Playwright disponível, sem usar rede externa em testes padrão.
- Segurança: checar `.gitignore`, ausência de tokens, nenhuma rota de compra/pagamento/ads, nenhuma ação paga padrão, SSRF e prompt injection. Revisar dependências e avisar sobre problemas restantes.

**Definition of Done P0:** iniciar com instruções reproduzíveis em Windows; banco persiste após restart; UI acessível localmente; fluxo CSV → pipeline → ranking → detalhe → cenário → relatório funciona do início ao fim; fixture isolada funciona; modo real vazio mostra pendências reais; scheduler configurável funciona em teste; conectores reportam estado verdadeiro; cálculos validados; todos os testes executáveis passam ou falhas são detalhadas. Integração CJ real exige credencial e resposta real, e deve permanecer explicitamente “não validada ao vivo” até isso ocorrer. Não apresentar mock como integração funcional ao vivo. Não marcar tarefas concluídas sem artefatos/testes.

## 18. Ordem de implementação e autonomia

1. Inspecionar diretório atual, SO, versões, espaço disponível e recursos; não sobrescrever trabalho existente. Verificar docs e decidir versões/contratos. Criar `docs/implementation-plan.md` com backlog, dependências e critérios objetivos. Não parar apenas no plano.
2. Scaffold, schemas, migrations, configuração e testes de finanças/score; validar antes da UI.
3. Implementar adaptadores, CSV, fixtures, proveniência e pipeline. Priorizar integração CJ documentada; registrar bloqueios externos. Rodar testes.
4. API, scheduler, relatórios e watchlist; verificar pipeline end-to-end local.
5. Frontend real conectado à API; estados e filtros, interface polida. Não gastar tempo em design sem funcionalidade.
6. Skill, agentes, scripts PowerShell, README, testes E2E, revisão de segurança e documentação. Demonstrar execução local com dados fictícios e importação separada; se credencial já disponível e autorização permitir, fazer um smoke test pequeno de consulta real, sem compra nem custo extra.
7. Relatar entrega: arquivos criados, comandos, testes e resultados, o que está realmente funcional, limitações, integrações pendentes, credenciais necessárias e próxima ação para operar sem gastar.

Trabalhar autonomamente em tarefas reversíveis e seguras. Perguntar somente quando credencial, autorização externa, mudança destrutiva ou gasto for indispensável. Não esperar credenciais para implementar MVP via CSV. Não prometer conclusão futura, não mascarar erros. Manter `docs/progress.md` atualizado a cada etapa com comandos/testes executados e pendências; registrar decisões e trade-offs. Quando houver limites de contexto, atualizar documentação e deixar projeto em estado executável.

## 19. Comandos e operação esperada

Fornecer comandos exatos após implementar, incluindo equivalentes PowerShell para setup, migrations, iniciar backend/frontend/scheduler, importar CSV, executar pesquisa limitada e exportar. CLI sugerida (adaptar ao código real, não apenas documentar comandos inexistentes):

```powershell
.\scripts\setup.ps1
.\scripts\start.ps1
.\scripts\test.ps1
```

```text
python -m app.cli providers status
python -m app.cli research run --countries US,GB,PT,DE,FR --max-products 50
python -m app.cli research status <run-id>
python -m app.cli reports export <run-id> --format markdown
```

README deve esclarecer: credenciais necessárias e onde obtê-las oficialmente; como importar CSV; como consultar primeiro um único SKU; como ativar fontes individualmente; como desligar jobs; como ajustar orçamento e filtros; como visualizar resultados; como fazer backup; como diagnosticar erros; por que não há relatório real sem fontes. Incluir checklist de operação comercial, separado de implementação, com validação do produto, fornecedor, pagamentos, tributos, qualidade, política de devolução, preço e caixa.

## 20. Referências e limites de verificação

Documentos oficiais consultados em 27/11/2026 para orientar esta especificação: CJ API e MCP, Google Trends API alfa, Google Ads Keyword Planning e Developer Token, TikTok Commercial Content API. URLs nas seções 5 e 13. A documentação poderá mudar; Claude Code deve rever os contratos atuais antes da integração. Não houve teste autenticado de API nesta elaboração. Disponibilidade de APIs, cotas, acesso ao catálogo e dados de venda por país dependem de credenciais, região, aprovação e condições vigentes. As metas, filtros, pesos, estrutura visual e arquitetura são decisões propostas, não requisitos de fornecedores nem garantias de lucratividade.

## 21. Resultado comercial esperado (não garantido)

Ao abrir o sistema, o operador deve conseguir descobrir e importar produtos, filtrar países e fornecedores, identificar quais evidências faltam, simular margens e caixa e escolher uma oportunidade verificável para teste comercial sem ultrapassar R$ 300. Um relatório vazio ou com pendências explícitas é mais útil do que números inventados. O objetivo final é reduzir tempo de pesquisa, não substituir o julgamento humano nem garantir renda.

**Instrução final:** execute a implementação P0 agora no ambiente do Claude Code, utilizando esta especificação como contrato. Priorize uma fatia vertical funcional em vez de dezenas de telas falsas. Mantenha P1/P2 separados e não deixe integrações indisponíveis bloquearem o núcleo. Entregue evidências de funcionamento e instruções de operação reais.
