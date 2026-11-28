# Plano de implementação — P0 (rastreabilidade)

Legenda: ✅ feito e testado · 🟡 feito com limitação documentada · ⏳ pendente · ⛔ fora do P0

| # | Requisito (seção) | Estado | Artefato | Teste |
|---|---|---|---|---|
| 1 | Banco local SQLite WAL, migrations (4, 6) | ✅ | `backend/app/models`, `migrations/versions/0001_initial_schema.py` | todos os testes rodam migrations |
| 2 | Proveniência/Evidence, classificações, dedup, snapshots (6) | ✅ | `services/catalog.py` | `test_imports.py`, `test_pipeline.py` |
| 3 | CJ API v2 consulta + capacidades/estado (5.1, 5.4) | 🟡 não validada ao vivo | `providers/cj.py` | `test_cj_provider.py` (20 casos) |
| 4 | MCP CJ opcional, allowlist leitura (5.1, 13) | 🟡 documentado, não configurado | `.claude/skills/global-hunter/SKILL.md` | — |
| 5 | Importação CSV guiada, templates, validação por linha, preview/commit (3, 5.4) | ✅ | `services/imports.py`, `/imports/*` | `test_imports.py`, `test_api.py` |
| 6 | Câmbio BCB PTAX + CSV (5) | 🟡 não acessível no build | `providers/fx_bcb.py` | via pipeline (desativado nos testes) |
| 7 | Motor financeiro Decimal, cenários, capital de giro (8) | ✅ | `services/finance.py` | `test_finance.py` (exemplo da seção 8) |
| 8 | Score, confiança, cobertura, gates (9) | ✅ | `services/scoring.py`, `services/analysis.py` | `test_scoring.py`, `test_pipeline.py` |
| 9 | Pipeline com quotas, checkpoints, cancelamento, estados (7) | ✅ | `jobs/pipeline.py`, `jobs/locks.py` | `test_pipeline.py` |
| 10 | Scheduler 06:00 America/Recife, recuperação, lock (7) | ✅ | `jobs/scheduler.py` | `test_scheduler.py` |
| 11 | Relatórios Markdown/CSV + comparação (15) | ✅ | `reports/builder.py`, `/reports/{id}` | `test_api.py` |
| 12 | Watchlist e eventos (11) | ✅ | `/watchlist`, `_compare_previous` | `test_api.py` |
| 13 | API REST /api/v1, erros estruturados, Host/Origin, limites (12) | ✅ | `api/*`, `main.py` | `test_api.py` |
| 14 | Interface web (11) | ver `docs/progress.md` | `frontend/` | vitest + Playwright |
| 15 | Skill + agentes + CLAUDE.md (13) | ✅ | `.claude/`, `CLAUDE.md` | formato conferido na doc oficial |
| 16 | Scripts PowerShell (16, 19) | 🟡 testados em pwsh 7/Linux | `scripts/*.ps1` | `test.ps1`, `cli.ps1` executados |
| 17 | Dados demo isolados e rotulados (2, 11) | ✅ | `data/demo/*.csv`, `demo.db` separado | `test_demo_evidence_in_real_db_is_blocked` |
| 18 | Segurança: segredos, SSRF, CSV injection, rotas proibidas (12, 16, 17) | ✅ | `csv_safety.py`, `logging.py` | `test_security.py`, `test_api.py` |
| 19 | IA opcional (14) | ⛔ P1 (`AI_PROVIDER=none`) | — | — |
| 20 | Telegram, adaptadores Google/TikTok/Meta, watch longitudinal avançado | ⛔ P1 | — | — |

## Próximas etapas sugeridas (P1)
1. Smoke test real da CJ com 1 SKU (`research run --max-products 5 --max-quoted 1`) e ajuste do contrato.
2. Validar BCB PTAX ao vivo; câmbio automático diário.
3. Termo âncora para comparabilidade de Trends entre consultas.
4. Alertas Telegram opt-in; LLM local opcional (Ollama) para resumos com `evidence_ids` validados.
