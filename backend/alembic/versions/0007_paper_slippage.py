"""paper trading: slippage paid at opening and closing, per leg

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-29 10:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0007'
down_revision: str | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICE = sa.Numeric(precision=28, scale=12)


def upgrade() -> None:
    op.add_column('paper_legs', sa.Column('entry_slippage_usd', PRICE, server_default='0', nullable=False))
    op.add_column('paper_legs', sa.Column('exit_slippage_usd', PRICE, nullable=True))


def downgrade() -> None:
    op.drop_column('paper_legs', 'exit_slippage_usd')
    op.drop_column('paper_legs', 'entry_slippage_usd')
