# Progresso

## 2026-11-28 — sessão 1 (MVP P0)
Ambiente de build: Linux (Ubuntu 24.04), Python 3.13, uv, Node 22, PowerShell 7.6 (instalado só para testar
scripts). Alvo do usuário: Windows (Ryzen 7 5800X, 32 GB) — não testado em Windows real.

Feito:
- Especificação versionada na raiz. Contrato CJ conferido na documentação oficial (28/11/2026).
- Backend completo do P0 (ver `implementation-plan.md`), CLI, scheduler, relatórios, demo isolada.
- Testes backend: `cd backend && uv run pytest -q` → **131 passed** (unit + integração; sem rede externa).
- `.\scripts\test.ps1 -BackendOnly` e `.\scripts\cli.ps1 providers status` executados com sucesso em pwsh 7 (Linux).
- Fluxo demo ponta a ponta: `demo seed` → `--demo research run --no-discover` → 3 `review_ready`,
  2 `below_target`, 5 `blocked`, 1 `not_viable`, demais `needs_evidence`.

Frontend: ver seção abaixo (atualizada ao concluir).

Pendências/bloqueios externos:
- CJ: requer `CJ_API_KEY` do operador → integração permanece **não validada ao vivo**.
- BCB PTAX: host bloqueado no ambiente de build; formato conferido via navegador do operador (resposta real EUR 20–27/11/2026) e coberto por teste de contrato.
- Scripts `setup/start/stop.ps1` precisam de execução em Windows real.
