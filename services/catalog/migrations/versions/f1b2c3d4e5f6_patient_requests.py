"""Store normal consultation requests for admin triage."""

from alembic import op
import sqlalchemy as sa

revision = "f1b2c3d4e5f6"
down_revision = "bcc9fe051634"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "patient_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("patient_id", sa.String(36), nullable=False),
        sa.Column("patient_profile_id", sa.String(100)),
        sa.Column("patient_name", sa.String(255), nullable=False),
        sa.Column("symptoms", sa.Text(), nullable=False),
        sa.Column("consultation_type", sa.String(16), nullable=False, server_default="NORMAL"),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id", ondelete="SET NULL")),
        sa.Column("preferred_date", sa.Date()),
        sa.Column("doctor_id", sa.String(36), sa.ForeignKey("doctors.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_patient_requests_patient_id", "patient_requests", ["patient_id"])
    op.create_index("ix_patient_requests_department_id", "patient_requests", ["department_id"])
    op.create_index("ix_patient_requests_doctor_id", "patient_requests", ["doctor_id"])
    op.create_index("ix_patient_requests_status", "patient_requests", ["status"])


def downgrade():
    op.drop_table("patient_requests")
