"""neutralize legacy top-up rows in store_orders

Migration 015 copied every ``store_orders`` top-up into ``balance_topups`` and
left the originals in place. Both tables were polled for pending payments, and
the legacy fulfilment path credited the balance without an idempotency key, so a
pending row could credit the user twice.

``balance_topups`` is now the only source of truth for top-ups. This migration
terminates the leftover copies so no poller, webhook or retry path can process
them again; the canonical row keeps its own state and is fulfilled normally.

Revision ID: 019
Revises: 018
Create Date: 2026-12-04 00:00:00.000000

"""

from typing import Optional, Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "019"
down_revision: Optional[str] = "018"
branch_labels: Optional[Sequence[str]] = None
depends_on: Optional[Sequence[str]] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE store_orders
            SET status = 'canceled',
                canceled_at = COALESCE(canceled_at, timezone('UTC', now())),
                updated_at = timezone('UTC', now()),
                provider_status = 'legacy_topup_migrated',
                fragment_error = 'Legacy top-up rows are fulfilled from balance_topups.'
            WHERE product_type = 'topup'
              AND status IN (
                  'creating_payment',
                  'pending_payment',
                  'payment_confirmed',
                  'fulfilling'
              )
            """
        )
    )


def downgrade() -> None:
    # The original statuses cannot be reconstructed safely; the canonical
    # balance_topups rows still hold the authoritative state.
    pass
