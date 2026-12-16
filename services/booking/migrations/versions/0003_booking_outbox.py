"""Store appointment snapshots and events awaiting Redis publication."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("appointments", sa.Column("snapshot", JSONB))
    op.add_column("appointments", sa.Column("cancel_reason", sa.Text()))
    op.create_table(
        "booking_outbox",
        sa.Column("sequence", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("event", JSONB, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("booking_outbox")
    op.drop_column("appointments", "cancel_reason")
    op.drop_column("appointments", "snapshot")
