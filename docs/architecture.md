# Arquitetura

Monorepo local, processo único por papel, sem nuvem, sem Docker obrigatório.

```
frontend (Next.js :3000) ──HTTP JSON──▶ API FastAPI (:8000, 127.0.0.1)
                                          │  ├─ executor (1 thread) para execuções manuais
                                          │  └─ SQLite WAL (data/global_hunter.db | data/demo/demo.db)
scheduler (processo dedicado, APScheduler) ┘   lock entre processos na tabela app_locks
CLI (python -m app.cli) ──────────────────────┘
```

## Camadas (backend/app)
| Camada | Responsabilidade | Não depende de |
|---|---|---|
| `core/` | config 12-factor, logs JSON com redação, `Money`/Decimal, erros de domínio | HTTP, DB |
| `services/finance.py`, `services/scoring.py` | domínio puro: cenários, capital de giro, score, confiança, gates | HTTP, DB |
| `providers/` | adaptadores externos com contrato comum (`health()`, `capabilities()`, operações) | DB (uso registrado via callback) |
| `services/` (catalog, imports, analysis, app_config, markets, registry) | persistência com proveniência, CSV, análise por oportunidade | HTTP |
| `jobs/` | pipeline, lock, executor, scheduler | HTTP |
| `reports/` | Markdown/CSV (com neutralização de fórmulas) | — |
| `api/` | rotas `/api/v1`, serialização Decimal→string, guardas Host/Origin | — |

## Fluxo de dados (seção 4)
adaptadores/CSV → `Evidence` + observações (preços, estoque, frete, sinais) → dedup/normalização →
snapshots append-only → pré-filtro (restrições, teto de custo) → cotações de frete limitadas →
cenários financeiros → dimensões do score + confiança → gates → `Opportunity` por execução →
comparação com execução anterior/watchlist → relatório.

## Decisões e trade-offs
- **SQLite WAL + lock em tabela**: suficiente para operador único; escrita serializada. Consumo de API
  durante uma execução é bufferizado e gravado na mesma transação para evitar `database is locked`.
  Migração para PostgreSQL é P2 (SQLAlchemy/Alembic já isolam o dialeto; Decimal é TEXT no SQLite).
- **Decimal como TEXT** no banco e **string** na API: evita qualquer conversão para float. Filtros numéricos
  de oportunidades são aplicados em Python (comparação textual seria incorreta) — ok para centenas/milhares
  de linhas por execução; indexar colunas numéricas reais é parte da migração P2.
- **Demo em banco separado** (isolamento físico) + `evidence_type=demo` + bloqueio defensivo no real.
- **Scheduler dedicado** (não dentro da API): reinícios da API não afetam o agendamento; `coalesce` e
  `max_instances=1` evitam rajadas; recuperação única de execução perdida em até 12 h.
- **Executor de 1 thread na API** para execuções manuais: simples, cancelamento cooperativo por flag no banco.
- **Sem LLM no caminho crítico**: `AI_PROVIDER=none`. Todo P0 funciona sem IA.
- **Contratos**: OpenAPI gerado em `/openapi.json` (`python -m app.cli openapi`); tipos TS do frontend
  escritos a partir dele.

## Segurança
Bind 127.0.0.1; `TrustedHost` próprio (anti DNS-rebinding); escrita só com Origin permitido ou sem
Origin/same-origin (CLI); CORS restrito; limite de upload; URLs importadas validadas (bloqueio de IP
privado/loopback/credenciais/esquemas perigosos) e nunca buscadas pelo servidor; CSV exportado com fórmulas
neutralizadas; segredos só no `.env`, mascarados na API e redigidos nos logs; allowlist de rotas CJ de leitura.
Exposição em rede exige novo desenho de autenticação + TLS (fora do P0).
