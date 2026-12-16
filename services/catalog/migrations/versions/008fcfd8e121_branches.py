"""Add branch ownership to published appointment slots."""
from alembic import op
import sqlalchemy as sa

revision = "008fcfd8e121"
down_revision = "9c8075df38b4"
branch_labels = None
depends_on = None
DEFAULT_BRANCH = "00000000-0000-4000-8000-000000000001"


def upgrade():
    branches = op.create_table(
        "branches",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("address", sa.String(255)),
    )
    op.bulk_insert(branches, [{"id": DEFAULT_BRANCH, "name": "Chi nhánh chính"}])
    op.add_column("time_slots", sa.Column("branch_id", sa.String(36), nullable=False, server_default=DEFAULT_BRANCH))
    op.create_foreign_key("fk_time_slots_branch", "time_slots", "branches", ["branch_id"], ["id"])
    op.create_index("ix_time_slots_branch_id", "time_slots", ["branch_id"])


def downgrade():
    op.drop_index("ix_time_slots_branch_id", table_name="time_slots")
    op.drop_constraint("fk_time_slots_branch", "time_slots", type_="foreignkey")
    op.drop_column("time_slots", "branch_id")
    op.drop_table("branches")
