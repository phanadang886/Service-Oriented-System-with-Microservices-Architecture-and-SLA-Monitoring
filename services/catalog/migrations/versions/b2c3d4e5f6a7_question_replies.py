"""Threaded replies for patient questions."""

from alembic import op
import sqlalchemy as sa

revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "question_replies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("question_id", sa.String(36), sa.ForeignKey("doctor_questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.String(36), nullable=True),
        sa.Column("author_role", sa.String(20), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_question_replies_question_id", "question_replies", ["question_id"])
    op.execute(
        "INSERT INTO question_replies (id, question_id, author_id, author_role, body, created_at) "
        "SELECT gen_random_uuid()::text, id, doctor_user_id, 'DOCTOR', answer, COALESCE(answered_at, created_at) "
        "FROM doctor_questions WHERE answer IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_index("ix_question_replies_question_id", table_name="question_replies")
    op.drop_table("question_replies")