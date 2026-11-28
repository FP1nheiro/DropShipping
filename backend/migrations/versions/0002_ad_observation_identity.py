"""ad observation identity includes product and market

Revision ID: 0002_ad_obs_identity
Revises: bf430ecd71eb
Create Date: 2026-11-28 07:45:00
"""
import sqlalchemy as sa
from alembic import op

import app.db.types

revision = '0002_ad_obs_identity'
down_revision = 'bf430ecd71eb'
branch_labels = None
depends_on = None

def _create(name: str, *constraints: sa.schema.SchemaItem) -> None:
    op.create_table(
        name,
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('platform', sa.String(length=30), nullable=False),
        sa.Column('canonical_ref', sa.String(length=400), nullable=False),
        sa.Column('url', sa.Text(), nullable=True),
        sa.Column('market', sa.String(length=2), nullable=True),
        sa.Column('advertiser', sa.String(length=200), nullable=True),
        sa.Column('first_seen', sa.Date(), nullable=True),
        sa.Column('last_seen', sa.Date(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=True),
        sa.Column('metrics', app.db.types.JSONText(), nullable=True),
        sa.Column('evidence_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['evidence_id'], ['evidence.id'], ),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        *constraints,
    )


def upgrade() -> None:
    # SQLite não remove UNIQUE sem nome: recria a tabela preservando as linhas (todas continuam únicas na chave nova)
    _create('_ad_observations_new')
    op.execute("INSERT INTO _ad_observations_new SELECT * FROM ad_observations")  # mesma ordem de colunas
    op.drop_index('ix_ad_observations_product_id', table_name='ad_observations')
    op.drop_table('ad_observations')
    op.rename_table('_ad_observations_new', 'ad_observations')
    op.create_index('ix_ad_observations_product_id', 'ad_observations', ['product_id'], unique=False)
    op.create_index('uq_ad_observation_identity', 'ad_observations',
                    ['product_id', 'platform', 'canonical_ref', sa.text("coalesce(market, '')")], unique=True)


def downgrade() -> None:
    # volta à chave antiga mantendo a observação mais recente de cada (platform, canonical_ref)
    _create('_ad_observations_old', sa.UniqueConstraint('platform', 'canonical_ref'))
    op.execute("INSERT INTO _ad_observations_old SELECT * FROM ad_observations "
               "WHERE id IN (SELECT max(id) FROM ad_observations GROUP BY platform, canonical_ref)")
    op.drop_index('uq_ad_observation_identity', table_name='ad_observations')
    op.drop_index('ix_ad_observations_product_id', table_name='ad_observations')
    op.drop_table('ad_observations')
    op.rename_table('_ad_observations_old', 'ad_observations')
    op.create_index('ix_ad_observations_product_id', 'ad_observations', ['product_id'], unique=False)
