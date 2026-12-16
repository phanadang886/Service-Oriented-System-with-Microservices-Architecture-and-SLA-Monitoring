"""Mark doctors who can take periodic health-check appointments."""

from alembic import op
import sqlalchemy as sa

revision = "c3d4e5f6a7b8"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("doctors", sa.Column("is_general_practice", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_index("ix_doctors_general_practice", "doctors", ["is_general_practice"])


def downgrade() -> None:
    op.drop_index("ix_doctors_general_practice", table_name="doctors")
    op.drop_column("doctors", "is_general_practice")