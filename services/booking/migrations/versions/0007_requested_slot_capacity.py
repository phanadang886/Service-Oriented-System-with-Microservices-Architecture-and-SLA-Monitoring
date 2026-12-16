"""Allow up to three requested consultations in one doctor time slot."""

from alembic import op
import sqlalchemy as sa


revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Capacity is enforced transactionally in Booking with a per-slot advisory
    # lock, so three confirmed rows can coexist while cancellations remain
    # available for the same slot.
    op.drop_index("uniq_active_slot", table_name="appointments")


def downgrade() -> None:
    op.create_index(
        "uniq_active_slot",
        "appointments",
        ["slot_id"],
        unique=True,
        postgresql_where=sa.text("status = 'CONFIRMED'"),
    )
