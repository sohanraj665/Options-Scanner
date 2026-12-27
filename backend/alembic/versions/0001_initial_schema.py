"""initial schema: venues, instruments, market_snapshots (TimescaleDB hypertable)

Revision ID: 0001
Revises:
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICE = sa.Numeric(28, 12)
TS = postgresql.TIMESTAMP(timezone=True)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "venues",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("display_name", sa.String(64), nullable=False),
        sa.Column("data_source", sa.String(32), nullable=False),
        sa.Column("source_confidence", sa.String(16), nullable=False),
        sa.Column("option_underlyings", postgresql.ARRAY(sa.String(16)), nullable=False),
        sa.Column("evidence_doc", sa.String(255), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_venues"),
        sa.UniqueConstraint("code", name="uq_venues_code"),
    )
    op.create_index("ix_venues_data_source", "venues", ["data_source"])

    op.create_table(
        "instruments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("data_source", sa.String(32), nullable=False),
        sa.Column("source_symbol", sa.String(64), nullable=False),
        sa.Column("underlying", sa.String(16), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("option_type", sa.String(1), nullable=True),
        sa.Column("strike", PRICE, nullable=True),
        sa.Column("expiry", TS, nullable=True),
        sa.Column("contract_size", PRICE, nullable=False),
        sa.Column("quote_currency", sa.String(8), nullable=False),
        sa.Column("settle_currency", sa.String(8), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_instruments"),
        sa.UniqueConstraint("data_source", "source_symbol", name="uq_instruments_source_symbol"),
        sa.CheckConstraint(
            "kind IN ('option', 'perpetual', 'future')", name="ck_instruments_kind_valid"
        ),
        sa.CheckConstraint(
            "(kind = 'option' AND option_type IN ('C', 'P') AND strike IS NOT NULL "
            "AND expiry IS NOT NULL) OR (kind <> 'option' AND option_type IS NULL)",
            name="ck_instruments_option_fields",
        ),
    )
    op.create_index("ix_instruments_chain", "instruments", ["data_source", "underlying", "expiry"])

    op.create_table(
        "market_snapshots",
        sa.Column("time", TS, nullable=False),
        sa.Column("instrument_id", sa.Integer(), nullable=False),
        *[
            sa.Column(name, PRICE, nullable=True)
            for name in (
                "best_bid", "best_bid_size", "best_ask", "best_ask_size",
                "mark_price", "index_price", "underlying_price",
                "bid_iv", "ask_iv", "mark_iv", "delta", "gamma", "vega", "theta", "rho",
            )
        ],
        sa.PrimaryKeyConstraint("time", "instrument_id", name="pk_market_snapshots"),
        sa.ForeignKeyConstraint(
            ["instrument_id"], ["instruments.id"],
            name="fk_market_snapshots_instrument_id_instruments", ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_market_snapshots_instrument_time", "market_snapshots", ["instrument_id", "time"]
    )

    # TimescaleDB: enable and convert to a hypertable when the extension is available;
    # on plain PostgreSQL this block is a no-op and the table stays a normal table.
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'timescaledb') THEN
            CREATE EXTENSION IF NOT EXISTS timescaledb;
            PERFORM create_hypertable('market_snapshots', 'time',
                                      chunk_time_interval => INTERVAL '1 day',
                                      if_not_exists => TRUE);
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("market_snapshots")
    op.drop_index("ix_instruments_chain", table_name="instruments")
    op.drop_table("instruments")
    op.drop_index("ix_venues_data_source", table_name="venues")
    op.drop_table("venues")
