"""Store general patient reviews for departments, doctors and clinic services."""

from alembic import op
import sqlalchemy as sa


revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "service_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("doctor_id", sa.Uuid(), nullable=True),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("review", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("score BETWEEN 1 AND 5", name="ck_service_review_score"),
    )
    op.create_index("ix_service_reviews_patient_id", "service_reviews", ["patient_id"])
    op.create_index("ix_service_reviews_department_id", "service_reviews", ["department_id"])
    op.create_index("ix_service_reviews_doctor_id", "service_reviews", ["doctor_id"])


def downgrade() -> None:
    op.drop_index("ix_service_reviews_doctor_id", table_name="service_reviews")
    op.drop_index("ix_service_reviews_department_id", table_name="service_reviews")
    op.drop_index("ix_service_reviews_patient_id", table_name="service_reviews")
    op.drop_table("service_reviews")
