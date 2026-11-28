from alembic import context

import app.models  # noqa: F401 — registra metadados
from app.db.base import Base
from app.db.session import make_engine

config = context.config
target_metadata = Base.metadata


def _db_path() -> str:
    path = config.attributes.get("db_path")
    if path:
        return str(path)
    from app.core.config import get_settings

    return str(get_settings().active_db_path)


def run_migrations_offline() -> None:
    context.configure(url=f"sqlite:///{_db_path()}", target_metadata=target_metadata, literal_binds=True,
                      render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = make_engine(_db_path())
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
