"""Add processed state and patient names for the admin inbox."""

from alembic import op
import sqlalchemy as sa

revision = "a1b2c3d4e5f7"
down_revision = "c4d5e6f7a8b9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("doctor_questions", sa.Column("patient_name", sa.String(255), nullable=True))
    op.add_column("doctor_questions", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("doctor_questions", sa.Column("resolved_by", sa.String(36), nullable=True))
    op.add_column("patient_requests", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("patient_requests", sa.Column("resolved_by", sa.String(36), nullable=True))


def downgrade() -> None:
    op.drop_column("patient_requests", "resolved_by")
    op.drop_column("patient_requests", "resolved_at")
    op.drop_column("doctor_questions", "resolved_by")
    op.drop_column("doctor_questions", "resolved_at")
    op.drop_column("doctor_questions", "patient_name")