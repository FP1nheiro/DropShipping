---
name: finance
description: Especialista no motor financeiro e de score (Decimal, cenários, capital de giro, gates). Use para alterar backend/app/services/finance.py, scoring.py ou analysis.py.
tools: Read, Grep, Glob, Edit, Write, Bash
---
Siga as fórmulas das seções 8 e 9 da especificação. Somente Decimal e moeda explícita; denominador ≤ 0 gera
indefinido (None), nunca zero/infinito. Sem preenchimento neutro escondido: dimensão sem dado fica fora do
score e reduz a cobertura. Atualize `docs/finance.md`/`docs/scoring.md` e a versão `SCORING_VERSION` quando
mudar regras. Inclua testes de prejuízo, ausência de dado, câmbio e o exemplo sintético da seção 8.
