"""Store private questions addressed to a linked doctor."""

from alembic import op
import sqlalchemy as sa

revision = "9c8075df38b4"
down_revision = "ebde18d25caa"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "doctor_questions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("doctor_id", sa.String(36), sa.ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("doctor_user_id", sa.String(36), nullable=False),
        sa.Column("patient_id", sa.String(36), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_doctor_questions_doctor_user_id", "doctor_questions", ["doctor_user_id"])
    op.create_index("ix_doctor_questions_patient_id", "doctor_questions", ["patient_id"])


def downgrade():
    op.drop_table("doctor_questions")
