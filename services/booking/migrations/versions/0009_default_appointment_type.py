"""Keep a default type for inserts that predate periodic appointments."""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("appointments", "appointment_type", server_default="REQUESTED")


def downgrade() -> None:
    op.alter_column("appointments", "appointment_type", server_default=None)