"""opportunity_episodes: how long each cross-venue opportunity stayed live

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICE = sa.Numeric(28, 12)
TS = postgresql.TIMESTAMP(timezone=True)


def upgrade() -> None:
    op.create_table(
        "opportunity_episodes",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("venue_code", sa.String(32), nullable=False),
        sa.Column("pair_key", sa.String(64), nullable=False),
        sa.Column("direction", sa.String(16), nullable=False),
        sa.Column("asset", sa.String(16), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("strike", PRICE, nullable=False),
        sa.Column("option_type", sa.String(1), nullable=False),
        sa.Column("first_seen", TS, nullable=False),
        sa.Column("last_seen", TS, nullable=False),
        sa.Column("ended_at", TS, nullable=False),
        sa.Column("end_reason", sa.String(16), nullable=False),
        sa.Column("scans", sa.Integer(), nullable=False),
        sa.Column("open_net", PRICE, nullable=False),
        sa.Column("peak_net", PRICE, nullable=False),
        sa.Column("last_net", PRICE, nullable=False),
        sa.Column("open_gross", PRICE, nullable=False),
        sa.Column("peak_gross", PRICE, nullable=False),
        sa.Column("peak_net_at_qty", PRICE, nullable=True),
        sa.Column("open_max_qty", PRICE, nullable=True),
        sa.Column("open_edge_to_risk", sa.Float(), nullable=True),
        sa.Column("gap_hours", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_episodes"),
    )
    op.create_index("ix_opportunity_episodes_first_seen", "opportunity_episodes", ["first_seen"])
    op.create_index(
        "ix_opportunity_episodes_venue_first_seen", "opportunity_episodes", ["venue_code", "first_seen"]
    )


def downgrade() -> None:
    op.drop_index("ix_opportunity_episodes_venue_first_seen", table_name="opportunity_episodes")
    op.drop_index("ix_opportunity_episodes_first_seen", table_name="opportunity_episodes")
    op.drop_table("opportunity_episodes")
