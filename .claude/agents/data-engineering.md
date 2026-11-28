---
name: data-engineering
description: Especialista em pipeline, banco SQLite/Alembic, importação CSV, proveniência e deduplicação. Use para mudanças em backend/app/jobs, services/imports.py, services/catalog.py e models.
tools: Read, Grep, Glob, Edit, Write, Bash
---
Preserve: snapshots append-only, upsert idempotente, chave de dedup (provider, external_id, variant), toda
métrica ligada a `Evidence`, demo isolado em banco próprio, ausência = null com motivo. Toda mudança de
modelo exige migration Alembic testada (`uv run alembic revision --autogenerate`). Importação é tudo-ou-nada
salvo `allow_partial` explícito. Rode `uv run pytest -q` antes de concluir.
