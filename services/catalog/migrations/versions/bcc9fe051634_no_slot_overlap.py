"""Prevent overlapping published slots for a doctor across all branches."""
from alembic import op

revision = "bcc9fe051634"
down_revision = "008fcfd8e121"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute(
        "ALTER TABLE time_slots ADD CONSTRAINT ex_time_slots_doctor_overlap "
        "EXCLUDE USING gist (doctor_id WITH =, tstzrange(start_time, end_time, '[)') WITH &&)"
    )


def downgrade():
    op.drop_constraint("ex_time_slots_doctor_overlap", "time_slots", type_="exclude")
