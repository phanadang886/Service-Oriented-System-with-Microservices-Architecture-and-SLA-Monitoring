"""Allow questions to be sent to the hospital without a doctor assignment."""

from alembic import op


revision = "c4d5e6f7a8b9"
down_revision = "f1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("doctor_questions", "doctor_id", nullable=True)
    op.alter_column("doctor_questions", "doctor_user_id", nullable=True)


def downgrade():
    # Existing hospital-routed questions cannot be made non-null again safely.
    op.alter_column("doctor_questions", "doctor_user_id", nullable=False)
    op.alter_column("doctor_questions", "doctor_id", nullable=False)
