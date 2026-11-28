# Dados de demonstração (SINTÉTICOS)

Tudo nesta pasta é **fictício**, criado apenas para demonstrar o fluxo da aplicação.
Nenhum preço, frete, volume de busca, anúncio, tributo ou câmbio aqui é observação real.

- Carregados somente no banco isolado `data/demo/demo.db` via `python -m app.cli demo seed`.
- Toda evidência importada no modo demo recebe `evidence_type = demo`.
- O banco real (`data/global_hunter.db`) nunca recebe estes arquivos; se alguma evidência demo
  aparecer no ambiente real, a oportunidade é bloqueada e excluída do ranking.
- `{{DATE-N}}` é substituído pela data de N dias atrás no momento do seed.
- Remover: `python -m app.cli demo reset`.
