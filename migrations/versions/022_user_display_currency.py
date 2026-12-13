"""add the user display currency preference

``users.currency`` stores an explicit display currency chosen in the profile.
NULL keeps the previous behaviour: derive the currency from the account
language. The ledger stays in USD cents; this column only affects presentation.

Revision ID: 022
Revises: 021
Create Date: 2026-12-13 00:00:00.000000

"""

from typing import Optional, Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "022"
down_revision: Optional[str] = "021"
branch_labels: Optional[Sequence[str]] = None
depends_on: Optional[Sequence[str]] = None

_CONSTRAINT_NAME = "ck_users_currency_supported"


def upgrade() -> None:
    op.add_column("users", sa.Column("currency", sa.String(length=3), nullable=True))
    op.create_check_constraint(
        _CONSTRAINT_NAME,
        "users",
        "currency IS NULL OR currency IN ('USD', 'UAH', 'RUB')",
    )


def downgrade() -> None:
    op.drop_constraint(_CONSTRAINT_NAME, "users", type_="check")
    op.drop_column("users", "currency")
