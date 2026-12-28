"""paper trading: single-leg orders on one venue (order-book fills)

A paper trade is now either a Cross Scanner pair (kind 'pair') or one leg on one venue
(kind 'single'). Single legs have no scanner promise, so those columns become nullable.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-28 10:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICE = sa.Numeric(precision=28, scale=12)
PROMISE = ("expected_gross_unit", "expected_net_unit", "expected_net_usd")


def upgrade() -> None:
    op.add_column(
        "paper_trades", sa.Column("kind", sa.String(length=8), nullable=False, server_default="pair")
    )
    for col in PROMISE:
        op.alter_column("paper_trades", col, existing_type=PRICE, nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM paper_trades WHERE kind = 'single'")
    for col in PROMISE:
        op.alter_column("paper_trades", col, existing_type=PRICE, nullable=False)
    op.drop_column("paper_trades", "kind")
