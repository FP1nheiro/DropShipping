# Global Hunter AI

Plataforma **privada e local** de inteligência comercial para dropshipping internacional: descobre e importa
produtos, compara países e fornecedores, calcula margem e capital de giro com `Decimal`, atribui um score
explicável com confiança e separa o que é **observado, estimado, assumido ou ausente**. Custo adicional: R$ 0.

> Não garante vendas nem lucro. Não faz compras, pedidos, anúncios nem cria contas. Decisão final é humana.
> Especificação mestre: [`Global_Hunter_AI_Especificacao.md`](Global_Hunter_AI_Especificacao.md).

## 1. Requisitos (Windows)
- **Python 3.12 ou 3.13** — https://www.python.org/downloads/ (marque *Add python.exe to PATH*).
- **Node.js LTS (20.9+)** — https://nodejs.org/
- Opcional e recomendado: **uv** (instala dependências pelo lockfile) — https://docs.astral.sh/uv/ .
  Sem uv, o setup usa `venv` + `pip` com `backend/requirements.txt` fixado.
- Se o PowerShell bloquear scripts: `Set-ExecutionPolicy -Scope Process Bypass` (vale só para a janela atual).

## 2. Instalação e execução
```powershell
cd C:\caminho\para\DropShipping
.\scripts\setup.ps1 -Demo      # dependências, .env, migrations e banco DEMO isolado
.\scripts\start.ps1 -Demo      # demonstração com dados fictícios (banner permanente, sem chamadas externas)
# abra http://127.0.0.1:3000   (API: http://127.0.0.1:8000/docs)
.\scripts\stop.ps1
.\scripts\start.ps1            # modo REAL (banco data\global_hunter.db, começa vazio)
.\scripts\test.ps1             # testes (adicione -E2E para Playwright)
```
`start.ps1` inicia três processos: API (127.0.0.1:8000), scheduler (pesquisa diária às 06:00
America/Recife, enquanto o PC estiver ligado) e interface (127.0.0.1:3000). Logs em `data\logs\`.
Nada é instalado para iniciar com o Windows; se quiser, crie você mesmo uma tarefa no Agendador apontando
para `scripts\start.ps1`.

## 3. Integrações
| Fonte | Estado | O que precisa |
|---|---|---|
| CJdropshipping API v2 (catálogo, variantes, estoque, frete) | Implementada, **não validada ao vivo** | `CJ_ENABLED=true` e `CJ_API_KEY` no `.env` (painel CJ → Authorization → API). Gratuita; consome pontos (50.000/dia na conta base) |
| BCB PTAX (câmbio de referência) | Implementada, sem chave | Internet; validação na 1ª execução |
| Importação CSV (8 templates) | Funcionando | — |
| Google Trends, Keyword Planner, TikTok, Meta Ads Library, outros fornecedores, concorrentes | Via CSV | APIs exigem aprovação/OAuth (P1) |
| MCP oficial CJ | Opcional, não configurado | Autorização sua; usar só ferramentas de leitura (ver Skill) |

**Credenciais**: edite apenas o arquivo `.env` local (ignorado pelo Git). Nunca cole chaves no chat, em issues
ou na interface. A API e a UI mostram só "configurada/ausente".

## 4. Primeira pesquisa real (passo a passo, sem gastar)
1. `.\scripts\start.ps1` e abra Configurações:
   - confira orçamento (R$ 300), reserva (R$ 70), custo alvo/teto (US$ 6/8), países e termos de busca;
   - em **Custos e tributos**, informe com fonte: `gateway_fee_pct` e `gateway_fee_fixed` (obrigatório; use 0 se não houver tarifa fixa), `platform_fee_pct`,
     `fx_spread_pct`, `loss_provision_pct` e `collected_tax_rate` dos mercados que quer testar
     (percentuais como fração: 0.2 = 20%). Sem isso, as oportunidades ficam em "Faltam evidências".
2. Dados de produtos — escolha um caminho:
   - **CJ**: coloque `CJ_ENABLED=true` e `CJ_API_KEY=...` no `.env`, reinicie e teste pequeno:
     `.\scripts\cli.ps1 providers status` e depois
     `.\scripts\cli.ps1 research run --countries US --max-products 5 --max-quoted 1`
     (≈ 50 pts por busca + 10 por detalhe + 10 por cotação). Confira os pontos em *Runs & Reports*.
   - **CSV**: baixe o template em Configurações > Importar (`products`, depois `shipping`), preencha com o que
     você observou no fornecedor e importe (pré-visualização → confirmar).
3. Demanda por país: exporte do **Keyword Planner** (template `keywords`) e/ou o `multiTimeline.csv` do
   **Google Trends** (importação nativa: informe mercado e produto). Concorrentes: template `competitors`
   (3–5 ofertas comparáveis). Anúncios observados: template `ads`.
4. Rode **Pesquisar agora** (ou `.\scripts\cli.ps1 research run --countries US,GB,PT,DE,FR --max-products 50`).
5. Veja *Winning Products* filtrando "Pronto p/ revisão", abra o detalhe (score, evidências, cenários,
   pendências, checklist regulatório) e baixe o relatório (`.\scripts\cli.ps1 reports export <id>`).

**Por que pode não haver nenhum resultado?** Sem fonte de produto, demanda, frete, tributo e taxa do gateway
o sistema não inventa números: mostra pendências e tarefas de importação. Isso é intencional.

## 5. Comandos úteis (CLI)
```powershell
.\scripts\cli.ps1 providers status
.\scripts\cli.ps1 research run --countries US,GB,PT,DE,FR --max-products 50 [--no-discover] [--max-quoted 3]
.\scripts\cli.ps1 research status <id>      |  .\scripts\cli.ps1 research cancel <id>
.\scripts\cli.ps1 reports export <id> --format markdown|csv [--out arquivo]
.\scripts\cli.ps1 import <tipo> <arquivo.csv> [--yes] [--allow-partial] [--context '{"market":"US","product_name":"..."}']
.\scripts\cli.ps1 backup                     # cópia consistente do SQLite em data\backups\
.\scripts\cli.ps1 --demo demo reset ; .\scripts\cli.ps1 demo seed
```
Tipos de importação: `products`, `shipping`, `competitors`, `trends`, `keywords`, `ads`, `costs`, `fx`.
Consultar um único SKU: importe só esse produto (ou rode CJ com `--max-products 1 --max-quoted 1`) e use
*Supplier Finder → Solicitar nova cotação* (mostra a prévia de pontos antes de consumir).

Ligar/desligar fontes: variáveis `*_ENABLED` no `.env`. Desligar jobs: `schedule_enabled=false` em
Configurações ou `start.ps1 -NoScheduler`. Restaurar backup: `stop.ps1`, copiar o arquivo para
`data\global_hunter.db`, `start.ps1`. Diagnóstico: `docs/operations.md`.

## 6. Checklist comercial antes de qualquer teste (separado da implementação)
- [ ] Produto permitido no país (sem alegações, certificações exigidas verificadas, GPSR/segurança na UE).
- [ ] Fornecedor: amostra pedida e avaliada, prazo de processamento confirmado, rastreio real.
- [ ] Frete e prazo confirmados para CEPs reais do público-alvo; DDP/DAP e quem paga impostos.
- [ ] Tributos (IVA/IOSS/VAT/GST/sales tax) validados com profissional; nada aqui é orientação tributária.
- [ ] Gateway: taxas, retenção de repasse, chargeback e moeda de liquidação confirmados.
- [ ] Política de devolução e atendimento definidas conforme a lei local.
- [ ] Preço final comparado com concorrentes reais (unidade, bundle, frete, impostos).
- [ ] Caixa: pedidos simultâneos ≤ capacidade calculada; reserva de R$ 70 intocada.
- [ ] Aprovação registrada em *Revisão humana* (não dispara compra nem publicação).

## 7. Estrutura e documentação
`backend/` (FastAPI, SQLAlchemy, Alembic, APScheduler) · `frontend/` (Next.js) · `scripts/` (PowerShell) ·
`data/` (bancos e exportações locais, ignorados pelo Git; `data/demo` = fixtures sintéticas) ·
`.claude/` (Skill `global-hunter` e agentes) · `docs/`: [arquitetura](docs/architecture.md),
[fontes](docs/sources.md), [score](docs/scoring.md), [finanças](docs/finance.md),
[operação](docs/operations.md), [limitações](docs/limitations.md),
[plano](docs/implementation-plan.md), [progresso](docs/progress.md).

Desenvolvimento em Linux/macOS: `cd backend && uv sync && uv run pytest -q && uv run python -m app.cli --help`;
`cd frontend && npm ci && npm run dev`.
E2E (uma vez por máquina: `cd frontend && npx playwright install chromium`; requer `uv`): `.\scripts\test.ps1 -E2E` ou `npm run e2e`.
