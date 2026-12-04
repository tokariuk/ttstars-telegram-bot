"""add moderation ban flag

``blocked_at`` is written both by admin bans and by delivery failures (the user
blocked the bot, a broadcast failed). Treating it as a ban locks out every user
who ever blocked the bot. This migration adds a dedicated ``banned_at`` column
for moderation and leaves ``blocked_at`` as delivery telemetry.

Revision ID: 020
Revises: 019
Create Date: 2026-12-04 00:00:00.000000

"""

from typing import Optional, Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "020"
down_revision: Optional[str] = "019"
branch_labels: Optional[Sequence[str]] = None
depends_on: Optional[Sequence[str]] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("banned_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "banned_at")
