"""Engine SQLite em modo WAL, sessão por unidade de trabalho."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_engines: dict[str, Engine] = {}
_factories: dict[str, sessionmaker[Session]] = {}


def _configure_sqlite(dbapi_conn, _record) -> None:  # noqa: ANN001
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA busy_timeout=10000")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.close()


def make_engine(db_path: Path | str) -> Engine:
    url = "sqlite://" if str(db_path) == ":memory:" else f"sqlite:///{Path(db_path).as_posix()}"
    if str(db_path) != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15}, future=True)
    event.listen(engine, "connect", _configure_sqlite)
    return engine


def get_engine(db_path: Path | str | None = None) -> Engine:
    key = str(db_path or get_settings().active_db_path)
    if key not in _engines:
        _engines[key] = make_engine(key)
        _factories[key] = sessionmaker(bind=_engines[key], expire_on_commit=False, future=True)
    return _engines[key]


def get_session_factory(db_path: Path | str | None = None) -> sessionmaker[Session]:
    key = str(db_path or get_settings().active_db_path)
    get_engine(key)
    return _factories[key]


def reset_engines() -> None:
    for e in _engines.values():
        e.dispose()
    _engines.clear()
    _factories.clear()


@contextmanager
def session_scope(db_path: Path | str | None = None) -> Iterator[Session]:
    session = get_session_factory(db_path)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
