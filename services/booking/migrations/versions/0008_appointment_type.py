"""Track whether an appointment is a periodic health check."""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "appointments",
        sa.Column("appointment_type", sa.String(16), server_default="REQUESTED", nullable=False),
    )
    op.alter_column("appointments", "appointment_type", server_default=None)
    op.create_index("ix_appointments_type", "appointments", ["appointment_type"])


def downgrade() -> None:
    op.drop_index("ix_appointments_type", table_name="appointments")
    op.drop_column("appointments", "appointment_type")