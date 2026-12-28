"""paper trading: pending single-leg limit orders

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-28 16:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICE = sa.Numeric(precision=28, scale=12)
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "paper_orders",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("contract_key", sa.String(length=64), nullable=False),
        sa.Column("venue_code", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=False),
        sa.Column("qty", PRICE, nullable=False),
        sa.Column("limit_price", PRICE, nullable=False),
        sa.Column("expiry", TS, nullable=False),
        sa.Column("reserved_usdt", PRICE, nullable=False),
        sa.Column("closed_at", TS, nullable=True),
        sa.Column("trade_id", sa.BigInteger(), nullable=True),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["paper_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["trade_id"], ["paper_trades.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_paper_orders_account_created", "paper_orders", ["account_id", "created_at"])
    op.create_index("ix_paper_orders_status", "paper_orders", ["status"])


def downgrade() -> None:
    op.drop_index("ix_paper_orders_status", table_name="paper_orders")
    op.drop_index("ix_paper_orders_account_created", table_name="paper_orders")
    op.drop_table("paper_orders")
