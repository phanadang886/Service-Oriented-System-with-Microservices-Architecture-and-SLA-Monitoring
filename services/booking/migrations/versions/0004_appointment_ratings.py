"""Store a single score per appointment."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "appointment_ratings",
        sa.Column("appointment_id", sa.Uuid(), sa.ForeignKey("appointments.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("doctor_id", sa.Uuid(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.CheckConstraint("score BETWEEN 1 AND 5", name="ck_appointment_rating_score"),
    )
    op.create_index("ix_appointment_ratings_doctor_id", "appointment_ratings", ["doctor_id"])


def downgrade():
    op.drop_table("appointment_ratings")
