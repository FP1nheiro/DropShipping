import sqlite3

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from app.db.base import Base
from app.db.migrate import alembic_config


def _seed_ad(path) -> None:
    con = sqlite3.connect(path)
    con.execute("INSERT INTO products (id, name, normalized_name, status, created_at, updated_at) "
                "VALUES (1, 'P', 'p', 'active', '2026-11-28', '2026-11-28')")
    con.execute("INSERT INTO evidence (id, provider, evidence_type, status, collected_at) "
                "VALUES (1, 'csv:ads_meta', 'observed', 'valid', '2026-11-28')")
    con.execute("INSERT INTO ad_observations (id, product_id, platform, canonical_ref, market, evidence_id) "
                "VALUES (1, 1, 'meta', 'AD-1', 'US', 1)")
    con.commit()
    con.close()


def test_ad_identity_migration_keeps_rows_and_roundtrips(tmp_path):
    db = tmp_path / "m.db"
    cfg = alembic_config(db)
    command.upgrade(cfg, "bf430ecd71eb")
    _seed_ad(db)
    command.upgrade(cfg, "head")
    con = sqlite3.connect(db)
    assert con.execute("SELECT product_id, platform, canonical_ref, market FROM ad_observations").fetchall() == \
        [(1, "meta", "AD-1", "US")]
    # a chave nova aceita o mesmo anúncio em outro mercado
    con.execute("INSERT INTO ad_observations (product_id, platform, canonical_ref, market, evidence_id) "
                "VALUES (1, 'meta', 'AD-1', 'GB', 1)")
    con.commit()
    con.close()
    command.downgrade(cfg, "bf430ecd71eb")
    command.upgrade(cfg, "head")
    con = sqlite3.connect(db)
    assert con.execute("SELECT count(*) FROM ad_observations").fetchone() == (1,)
    con.close()


def test_models_match_migrations(tmp_path):
    db = tmp_path / "s.db"
    command.upgrade(alembic_config(db), "head")
    with create_engine(f"sqlite:///{db}").connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], diff
