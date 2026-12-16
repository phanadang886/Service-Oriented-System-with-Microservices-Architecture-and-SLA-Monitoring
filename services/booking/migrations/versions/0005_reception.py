"""Store branch snapshot and check-in on new appointments."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("appointments", sa.Column("branch_id", sa.Uuid()))
    op.add_column("appointments", sa.Column("scheduled_at", sa.DateTime(timezone=True)))
    op.add_column("appointments", sa.Column("checked_in_at", sa.DateTime(timezone=True)))
    op.add_column("appointments", sa.Column("checked_in_by", sa.Uuid()))
    op.create_index("ix_appointments_branch_day", "appointments", ["branch_id", "scheduled_at", "id"],
                    postgresql_where=sa.text("status = 'CONFIRMED'"))


def downgrade():
    op.drop_index("ix_appointments_branch_day", table_name="appointments")
    for column in ("checked_in_by", "checked_in_at", "scheduled_at", "branch_id"):
        op.drop_column("appointments", column)
