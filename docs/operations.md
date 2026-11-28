# Operação

## Rotina diária
1. O scheduler (iniciado por `start.ps1`) roda às 06:00 America/Recife se o PC estiver ligado. Se o horário
   for perdido, uma única execução de recuperação roda ao iniciar (até 12 h depois).
2. Abra http://127.0.0.1:3000 → Dashboard → última execução → Winning Products (filtre `Pronto p/ revisão`).
3. Complete pendências importando CSV (Configurações > Importar) e rode "Pesquisar agora".

## Ligar/desligar
- Desligar jobs: Configurações → `schedule_enabled = false`, ou `start.ps1 -NoScheduler`.
- Ativar CJ: no `.env` local `CJ_ENABLED=true` e `CJ_API_KEY=<sua chave>` (painel CJ > Authorization > API);
  reinicie. Comece com `research run --max-products 5 --max-quoted 1` para medir pontos.
- Fontes P1 permanecem `false` até haver aprovação/credencial.

## Backup e restauração
`.\scripts\cli.ps1 backup` → `data\backups\global_hunter-AAAAMMDD-HHMMSS.db` (API online do SQLite).
Restaurar: `.\scripts\stop.ps1`, copie o backup para `data\global_hunter.db`, `.\scripts\start.ps1`.

## Diagnóstico
- Logs: `data\logs\api.log|.err.log`, `scheduler.*`, `frontend.*` (JSON, segredos redigidos).
- `.\scripts\cli.ps1 providers status` mostra o estado verdadeiro de cada fonte.
- Execução `partial`: alguma fonte falhou/indisponível (ver "Fontes indisponíveis" no relatório).
- `failed` com "lock ativo": outra execução em andamento (ou queda; o lock expira em 2 h).
- 401/403 da CJ: chave inválida/sem permissão — corrigir `.env`. `1600014`: API desativada por inatividade.

## Demo
`.\scripts\start.ps1 -Demo` usa `data\demo\demo.db` (fictício, sem chamadas externas, banner permanente).
Recriar: `.\scripts\cli.ps1 demo reset` e `.\scripts\cli.ps1 demo seed`.
