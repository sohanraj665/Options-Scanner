"""paper trading: chosen leverage on short single legs and limit orders

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-29 14:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0008'
down_revision: str | None = '0007'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICE = sa.Numeric(precision=28, scale=12)


def upgrade() -> None:
    op.add_column('paper_legs', sa.Column('leverage', PRICE, nullable=True))
    op.add_column('paper_orders', sa.Column('leverage', PRICE, nullable=True))


def downgrade() -> None:
    op.drop_column('paper_orders', 'leverage')
    op.drop_column('paper_legs', 'leverage')
