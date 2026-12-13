"""snapshot the fx rate used for fiat payments

Orders used to store only the provider amount in minor units, which is enough
to verify a payment but not to explain or reproduce it later. This migration
records the effective FX rate, the moment it was taken and where it came from,
so refunds and reconciliation never have to guess or re-convert.

Revision ID: 021
Revises: 020
Create Date: 2026-12-13 00:00:00.000000

"""

from typing import Optional, Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "021"
down_revision: Optional[str] = "020"
branch_labels: Optional[Sequence[str]] = None
depends_on: Optional[Sequence[str]] = None

_TABLES = ("store_orders", "balance_topups")


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(table, sa.Column("fx_rate", sa.Numeric(18, 8), nullable=True))
        op.add_column(
            table,
            sa.Column("fx_rate_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.add_column(table, sa.Column("fx_rate_source", sa.String(length=16), nullable=True))


def downgrade() -> None:
    for table in _TABLES:
        op.drop_column(table, "fx_rate_source")
        op.drop_column(table, "fx_rate_at")
        op.drop_column(table, "fx_rate")
