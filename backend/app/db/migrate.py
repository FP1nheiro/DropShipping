"""Aplica migrations Alembic programaticamente (usado por CLI, API e testes)."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import REPO_ROOT
from app.db.session import session_scope

BACKEND = REPO_ROOT / "backend"


def alembic_config(db_path: Path | str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.attributes["db_path"] = str(db_path)
    return cfg


def upgrade(db_path: Path | str) -> None:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(alembic_config(db_path), "head")
    from app.services.markets import seed_markets

    with session_scope(db_path) as db:
        seed_markets(db)
