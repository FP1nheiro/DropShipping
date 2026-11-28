# Limitações conhecidas (P0)

- **CJ não validada ao vivo**: implementada conforme a documentação oficial e testada com fixtures; sem
  credencial real, nenhuma resposta autêntica foi observada. O estado passa a "validada" após a 1ª resposta real.
- **BCB PTAX**: formato da resposta conferido com uma resposta real (28/11/2026), mas o adaptador só faz a chamada de verdade quando rodar no seu PC.
- **Windows**: scripts PowerShell testados com PowerShell 7 em Linux (sintaxe e execução de `cli.ps1`/`test.ps1`).
  `setup.ps1`/`start.ps1`/`stop.ps1` não foram executados em Windows real (Windows PowerShell 5.1).
- Demanda por país depende de importação (Keyword Planner/Trends). Sem ela, nenhum produto chega a
  `review_ready` — por design.
- Trends: comparação só dentro da mesma consulta; não há termo âncora entre consultas no P0.
- Frete CJ: 1 variante representativa por produto e 1 CEP representativo por país (cobertura limitada).
  `processing_days` da CJ não é retornado pelo `freightCalculate` → prazo considera só transporte e é
  listado como pendência.
- Estoque da listagem CJ (`warehouseInventoryNum`) é total, não por país; não é usado para inferir país.
- Tributos: nenhum valor pré-carregado; o operador informa por mercado com fonte (checklists não verificados).
- Filtros numéricos de oportunidades são feitos em memória (ok para a escala do MVP).
- Sem autenticação de usuário (bind local). Não expor à rede.
- P1/P2 não implementados: alertas Telegram, adaptadores Google/TikTok/Meta, LLM local, Shopify, PostgreSQL.
