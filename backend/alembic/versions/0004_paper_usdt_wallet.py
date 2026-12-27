"""paper trading in USDT: 5,000 USDT wallet, no INR conversion

Existing paper trades are deleted and every account restarts with the new balance, because
INR cash flows cannot be turned back into the USD flows they came from at one rate.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-27 14:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0004'
down_revision: str | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICE = sa.Numeric(precision=28, scale=12)
START_USDT = "5000"
START_INR = "200000"


def upgrade() -> None:
    op.execute("DELETE FROM paper_trades")  # legs go with them (ON DELETE CASCADE)

    op.alter_column('paper_accounts', 'starting_inr', new_column_name='starting_usdt')
    op.alter_column('paper_accounts', 'cash_inr', new_column_name='cash_usdt')
    op.execute(f"UPDATE paper_accounts SET starting_usdt = {START_USDT}, cash_usdt = {START_USDT}")

    op.alter_column('paper_trades', 'expected_inr', new_column_name='expected_usdt')
    op.alter_column('paper_trades', 'realized_usd', new_column_name='realized_usdt')
    op.drop_column('paper_trades', 'realized_inr')

    op.alter_column('paper_legs', 'margin_inr', new_column_name='margin_usdt')
    for col in ('fx_kind', 'entry_fx', 'entry_cash_inr', 'exit_fx', 'exit_cash_inr'):
        op.drop_column('paper_legs', col)


def downgrade() -> None:
    op.execute("DELETE FROM paper_trades")

    op.add_column('paper_legs', sa.Column('exit_cash_inr', PRICE, nullable=True))
    op.add_column('paper_legs', sa.Column('exit_fx', PRICE, nullable=True))
    op.add_column('paper_legs', sa.Column('entry_cash_inr', PRICE, nullable=False))
    op.add_column('paper_legs', sa.Column('entry_fx', PRICE, nullable=False))
    op.add_column('paper_legs', sa.Column('fx_kind', sa.String(length=8), nullable=False))
    op.alter_column('paper_legs', 'margin_usdt', new_column_name='margin_inr')

    op.add_column('paper_trades', sa.Column('realized_inr', PRICE, nullable=True))
    op.alter_column('paper_trades', 'realized_usdt', new_column_name='realized_usd')
    op.alter_column('paper_trades', 'expected_usdt', new_column_name='expected_inr')

    op.alter_column('paper_accounts', 'cash_usdt', new_column_name='cash_inr')
    op.alter_column('paper_accounts', 'starting_usdt', new_column_name='starting_inr')
    op.execute(f"UPDATE paper_accounts SET starting_inr = {START_INR}, cash_inr = {START_INR}")
